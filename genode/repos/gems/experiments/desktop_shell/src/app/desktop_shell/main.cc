/* Trusted local Blink document. No client pixels enter this address space. */
#include <base/attached_rom_dataspace.h>
#include <base/attached_dataspace.h>
#include <gui_session/connection.h>
#include <libc/component.h>
#include <os/reporter.h>
#include <vector>
#include <channel.h>
#include <algorithm>
#include "local_input.h"
#include "pool.h"

namespace Local {
using namespace Genode;
using Cmd = Gui::Session::Command;
using Result = Gui::Session::Associate_result;
using Id = Gui::View_id;
using Rect = Gui::Rect;
using Point = Gui::Point;
using Area = Gui::Area;

struct Window {
    unsigned id, w, h;
    std::string app;
    bool mounted;
};

/* Only accept the direct UI child of the fleet init. Names use the Studio
   manifest alphabet. A package called pad must never inherit Sketch's role. */
static std::string application(std::string label)
{
    if (label == "browser ->") return "web";
    if (label == "panel ->")   return "folio";
    if (label == "notes ->")   return "notes";
    if (label == "pad ->")     return "pad";

    constexpr char prefix[] = "fleet -> ";
    if (!label.starts_with(prefix)) return {};
    label.erase(0, sizeof(prefix)-1);
    if (label.ends_with(" ->")) label.resize(label.size()-3);
    if (!label.ends_with("_ui")) return {};
    label.resize(label.size()-3);
    if (label.empty() || label.size()>32 || label[0]<'a' || label[0]>'z' ||
        label.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_") != std::string::npos)
        return {};
    return "fleet/" + label;
}

struct Layer {
    unsigned id;
    Rect rect;
};

struct Desktop : Document_input, Channel::Handler {
    Constructible<Channel::Client> fleet;
    Constructible<Channel::Watch<Desktop>> changes;
    void changed_generation(std::string const &value) {
        blink_state("catalog",value.data(),value.size());
        flush();
    }
    void request(unsigned, std::string const &) override { }
    void response(std::string const &text) override {
        blink_state("fleet",text.data(),text.size());
        flush();
    }
    Libc::Env &env;
    Gui::Connection decor {env, "desktop"}, layout {env, "layouter"};
    Gui::Session_client mounts {decor.cap()};
    Attached_rom_dataspace list {env, "window_list"};
    Expanding_reporter focus {env,"focus"}, resize {env,"resize_request"};
    Area const screen {1920,1080};
    Rect const bounds {{0,0},screen};
    Dataspace_capability buffer() {
        decor.buffer({.area = screen, .alpha = false});
        return decor.framebuffer.dataspace();
    }
    Attached_dataspace fb {env.rm(),buffer()};
    Attached_rom_dataspace components {env, "components"};
    Signal_handler<Desktop> inspect {env.ep(), *this, &Desktop::component_update};
    bool inspecting = false;
    Signal_handler<Desktop> registry {env.ep(), *this, &Desktop::changed};
    Signal_handler<Desktop> input {env.ep(), *this, &Desktop::events};
    std::vector<Window> windows;
    unsigned serial = 0, frame = 0, chrome = 0, focused = ~0u;
    std::string pending;

    Window *lookup(unsigned id) {
        for (auto &win : windows) if (win.id == id) return &win;
        return nullptr;
    }

    bool mount(Window &w) {
        if (w.mounted) return true;
        for (;;) {
            switch (mounts.associate(Id{w.id}, {})) {
            case Result::OUT_OF_RAM:  decor.upgrade_ram(8*1024); continue;
            case Result::OUT_OF_CAPS: decor.upgrade_caps(2); continue;
            case Result::INVALID: warning("DESK stale mount ", w.id); return false;
            case Result::OK:
                log("DESK mounted ",w.app.c_str()," id=",w.id);
                w.mounted = true;
                return true;
            }
        }
    }

    void place(Id id, Rect r, bool client) {
        Rect const clip = Rect::intersect(bounds, r);
        Point const source = client ? r.at : Point{0,0};
        decor.enqueue<Cmd::Geometry>(id,clip);
        decor.enqueue<Cmd::Offset>(id,source - clip.at);
        decor.enqueue<Cmd::Front>(id);
    }

    /* One scene is a complete, ordered set. Validate before changing views.
       A client handle can occur only once. Zero identifies a chrome slice. */
    bool present(Node const &scene) {
        if (scene.attribute_value("serial",0u) != serial) return false;
        unsigned const target = scene.attribute_value("focus",0u);
        bool has_target = !target, valid = true;
        std::vector<Layer> layers;
        scene.for_each_sub_node("layer", [&] (Node const &item) {
            unsigned id = item.attribute_value("id",~0u);
            int x = item.attribute_value("x",0), y = item.attribute_value("y",0);
            unsigned w = item.attribute_value("w",0u), h = item.attribute_value("h",0u);
            if (!w || !h || w > screen.w || h > screen.h ||
                x < -int(screen.w) || x >= int(screen.w) ||
                y < -int(screen.h) || y >= int(screen.h)) { valid = false; return; }
            if (id) {
                auto win = lookup(id);
                if (!win || w != win->w || h != win->h) { valid = false; return; }
                for (auto const &layer : layers) if (layer.id == id) valid = false;
                if (target == id) has_target = true;
            }
            layers.push_back({id, {{x,y},{w,h}}});
        });
        if (!valid || !has_target) return false;
        for (auto const &layer : layers)
            if (layer.id && !mount(*lookup(layer.id))) return false;

        blink_pump();
        if (!blink_paint(fb.local_addr<void>(), screen.w * sizeof(uint32_t))) return false;
        auto slice = [] (unsigned i) { return Id{(1u<<31) + i}; };
        unsigned used = 0;
        auto paint = [&] (Rect rect) {
            Id id = slice(used++);
            if (used > chrome) {
                decor.view(id, {.title = {"chrome"}, .rect = {}, .front = false});
                ++chrome;
            }
            place(id,rect,false);
        };
        paint(bounds);
        for (auto &win : windows) {
            if (!win.mounted) continue;
            bool visible = false;
            for (auto const &layer : layers) if (layer.id == win.id) visible = true;
            if (!visible) {
                decor.destroy_view(Id{win.id});
                win.mounted = false;
            }
        }
        for (auto const &layer : layers) {
            if (layer.id) place(Id{layer.id},layer.rect,true);
            else paint(layer.rect);
        }
        while (chrome > used) decor.destroy_view(slice(--chrome));
        decor.execute();
        decor.framebuffer.refresh(bounds);
        if (focused != target) {
            focus.generate([&] (Generator &g) {
                if (target) g.node("window",[&] { g.attribute("id",target); });
                else g.attribute("desktop",true);
            });
            focused = target;
        }
        log("DESK frame=",++frame," registry=",serial," focus=",target," layers=",layers.size());
        return true;
    }

    void flush() {
        if (pending.empty()) return;
        std::string scene;
        pending.swap(scene);
        Node node {Const_byte_range_ptr(scene.data(),scene.size())};
        if (!present(node)) warning("DESK refused scene");
    }

    void component_update() {
        if (!inspecting) return;
        Libc::with_libc([&] {
            components.update();
            std::string data = "[";
            auto name = [&] (Node const &n) {
                auto s = n.attribute_value("name", String<36>());
                data += '"';
                for (char const *p = s.string(); *p; ++p) {
                    if (*p == '"' || *p == '\\') data += '\\';
                    data += static_cast<unsigned char>(*p) < 32 ? '?' : *p;
                }
                data += '"';
            };
            components.node().for_each_sub_node("child", [&] (Node const &n) {
                if (data.size() > 1) data += ',';
                data += "{\"name\":";
                name(n);
                for (auto key : {"bytes", "caps"}) {
                    if (!n.has_attribute(key)) continue;
                    data += ",\""; data += key; data += "\":";
                    data += std::to_string(n.attribute_value(key, 0UL));
                }
                if (n.has_attribute("exited")) data += ",\"exited\":true";
                data += ",\"deps\":[";
                bool first = true;
                n.for_each_sub_node("dep", [&] (Node const &dep) {
                    if (!first) data += ',';
                    name(dep);
                    first = false;
                });
                data += "]}";
            });
            data += ']';
            blink_state("components",data.data(),data.size());
            flush();
        });
    }

    void command(Node const &node) {
        if (node.has_type("inspect")) {
            inspecting = node.attribute_value("open", false);
            if (inspecting) inspect.local_submit();
            return;
        }
        unsigned id = node.attribute_value("id",0u);
        auto win = lookup(id);
        if (!win || node.attribute_value("serial",0u) != serial) return;
        unsigned w = node.attribute_value("width",0u), h = node.attribute_value("height",0u);
        if ((w || h) && (win->app!="pad" || !w || !h || w>screen.w || h>screen.h)) return;
        log("DESK request id=",id," size=",w,"x",h);
        resize.generate([&] (Generator &g) {
            g.node("window",[&] {
                g.attribute("id",id); g.attribute("width",w); g.attribute("height",h);
            });
        });
    }

    Blink_callbacks callbacks {
        this,
        [] (void *, char const *s) { log("DESK JS ",s); },
        [] (void *p, char const *s, size_t n) { static_cast<Desktop *>(p)->pending.assign(s,n); },
        [] (void *p, char const *s, size_t n) {
            auto &self = *static_cast<Desktop *>(p);
            if (n && s[0]=='{') {
                if (!self.fleet.constructed()) {
                    self.fleet.construct(self.env,self,"desktop");
                    self.changes.construct(self.env,self,"desktop");
                }
                if (!self.fleet->send(std::string(s,n))) warning("Atlas desktop request rejected");
            } else self.command(Node{Const_byte_range_ptr(s,n)});
        }
    };

    void changed() {
        Libc::with_libc([&] {
            list.update();
            std::vector<Window> next;
            std::string data = "{\"serial\":" + std::to_string(++serial) + ",\"windows\":[";
            list.node().for_each_sub_node("window",[&] (Node const &n) {
                unsigned id = n.attribute_value("id",0u);
                auto label = n.attribute_value("label",String<96>());
                auto const app = application(label.string());
                unsigned w = n.attribute_value("width",0u), h = n.attribute_value("height",0u);
                log("DESK registered ",label," id=",id," ",w,"x",h);
                if (!id || app.empty() || !w || !h || w>screen.w || h>screen.h) return;
                if (!next.empty()) data += ",";
                auto prior = lookup(id);
                next.push_back({id,w,h,app,prior && prior->mounted});
                data += "{\"id\":" + std::to_string(id) + ",\"app\":\"" + app +
                        "\",\"w\":" + std::to_string(w) + ",\"h\":" + std::to_string(h) + "}";
            });
            windows.swap(next);
            for (auto const &old : next)
                if (!lookup(old.id)) {
                    if (old.mounted) decor.release_view_id(Id{old.id});
                    log("DESK removed ",old.app.c_str()," id=",old.id);
                }
            data += "],\"activate\":" + std::to_string(list.node().attribute_value("activate",0u)) + "}";
            blink_state("windows",data.data(),data.size());
            flush();
        });
    }

    void events() {
        Libc::with_libc([&] {
            layout.input.for_each_event([&] (Input::Event const &ev) {
                if (ev.key_press(Input::KEY_SCREEN)) blink_state("menu","",0);
                else dispatch(ev);
            });
            flush();
        });
    }

    Desktop(Libc::Env &e) : env(e) {
        auto html = read("/index.html");
        if (!blink_start(&callbacks,html.data(),html.size(),"/icudtl.dat",
                         "/blink_resources.pak",screen.w,screen.h))
            throw Failure {"shell startup"};
        components.sigh(inspect);
        list.sigh(registry);
        layout.input.sigh(input);
        registry.local_submit();
        log("DESK shell ready");
    }
};
}

void Libc::Component::construct(Libc::Env &env)
{
    init_chromium_pool(env);
    Libc::with_libc([&] {
        try { static Local::Desktop desktop(env); }
        catch (Local::Failure const &f) { Genode::error(f.what); env.parent().exit(1); }
    });
}

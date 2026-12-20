/* One Genode application per Blink document. All calls into the renderer
 * run on the libc component entrypoint that created the V8 context. */
#include <base/attached_dataspace.h>
#include <base/attached_ram_dataspace.h>
#include "atlas.h"
#include "damage.h"
#include <base/attached_rom_dataspace.h>
#include <gui_session/connection.h>
#include <libc/component.h>
#include <fleet_memory.h>
#include "pool.h"
#include <os/reporter.h>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include "local_input.h"
#include <channel.h>
#include <timer_session/connection.h>

#ifdef FLEET_NATIVE
#include "mapping_probe.h"
#endif

#ifdef FLEET_PAGED_TABLES
#include "table_pages.h"
#ifdef FLEET_OWNER
#include "data_pages.h"
#endif
#endif

#ifdef FLEET_PAGE_ACTIVITY
#include "page_activity.h"
#endif

namespace Local {

struct Window : Document_input, Channel::Handler {
    Libc::Env &env;
#ifdef FLEET_PAGE_ACTIVITY
    Page_activity::Monitor activity {env};
    Genode::addr_t surface() { return Genode::addr_t(raster->local_addr<void>()); }
#endif
    bool const desktop;
    std::string const role = read("/role");
    bool const panel = role == "panel";
    bool const workbench = role == "relay";
    bool const html_client = workbench || role == "desktop_notes" || role == "relay_preview";
    bool const studio = html_client || role == "studio";
    bool const notebook = studio || role == "notebook";
    bool const notes = notebook || role == "notes";
    Genode::Constructible<Channel::Client> application;
    Genode::Constructible<Channel::Watch<Window>> watch;
    void changed_generation(std::string const &value) {
        blink_state("changed",value.data(),value.size());
    }
    Genode::Constructible<Timer::Connection> timer;
#ifdef FLEET_HEAP
    unsigned heap_ticks = 0;
#ifdef FLEET_PRESSURE
    unsigned observations = 0;
    void reclaim() {
        if (closing || !studio || !presented) return;
        sample_heap("before");
        auto const begin=timer->elapsed_us();
        if (!blink_low_memory()) return;
        auto const gc=timer->elapsed_us()-begin;
        sample_heap("collect");
        auto const start=timer->elapsed_us();
        blink_reclaim();
        auto const purge=timer->elapsed_us()-start;
        sample_heap("purge");
        Genode::log("PRESS59 gc_us=",gc," purge_us=",purge);
    }
#endif
    void sample_heap(char const *phase) {
        Fleet_heap_sample stats {};
        if (closing || !blink_heap_sample(&stats)) return;
#ifdef FLEET_NATIVE
        report_chromium_pool();
        report_mappings();
        capacity_sample(env, phase);
#endif
#ifdef FLEET_PAGED_TABLES
        Table_pages::instance(env).tables.report(phase);
#endif
        report_heap(env,stats,phase);
    }
#endif
    void tick() {
        Libc::with_libc([&] {
            // A page can update after a DOM timer without a new application reply.
            if (html_client) {
                try { paint(); } catch (Failure const &f) { fail(f); }
            } else if (studio) blink_pump();
            else blink_state("tick","null",4);
#ifdef FLEET_PAGE_ACTIVITY
            if (studio && presented && raster.constructed())
                activity.timer(workbench,surface(),size_t(area.w)*area.h*4);
#endif
#ifdef FLEET_HEAP
            // Four 250 ms Studio pulses match the worker's one-second cadence.
            if (studio && presented && ++heap_ticks == 4) {
                heap_ticks = 0;
                sample_heap("window");
#ifdef FLEET_PRESSURE_REPLAY
                // PA recommends a four second reclaim interval. Run once.
                if (++observations==4) reclaim();
#endif
            }
#endif
        });
    }
    Genode::Signal_handler<Window> pulse {env.ep(), *this, &Window::tick};
    void request(unsigned,std::string const &) override { }
    void response(std::string const &value) override {
        blink_state("state",value.data(),value.size());
        try { paint(); } catch (Failure const &f) { fail(f); }
    }
    // Each profile assigns the same rectangle in its Sculpt layouter.
    Gui::Area const area = workbench ? Gui::Area {1440,900}
                         : notes ? Gui::Area {800,768}
                         : !panel ? Gui::Area {464,480}
                         : desktop ? Gui::Area {800,992} : Gui::Area {1024,768};
    Gui::Connection gui {env};
    Genode::Dataspace_capability buffer() {
        gui.buffer({.area = area, .alpha = false});
        return gui.framebuffer.dataspace();
    }
    Genode::Attached_dataspace fb {env.rm(), buffer()};
    Gui::Top_level_view view {gui};

    Genode::Constructible<Genode::Attached_ram_dataspace> raster;
#ifdef FLEET_DIRECT_PAINT
    static constexpr bool private_raster = false;
#else
    static constexpr bool private_raster = true;
#endif
    unsigned presented = 0;

    void paint() {
        blink_pump();
        auto const row = area.w * sizeof(uint32_t);
        auto *dst = fb.local_addr<unsigned char>();
        auto *pixels = studio && private_raster ? raster->local_addr<unsigned char>() : dst;
        // Sample the first twelve presentations as in GENODE-015. Avoid
        // steady-state timer calls and unbounded serial logging on input.
        bool const sample = studio && presented < 12;
        auto const start = sample ? timer->elapsed_us() : 0;
        if (!blink_paint(pixels, row))
            throw Failure {"Blink did not paint"};
        if (!studio) {
            gui.framebuffer.refresh({{0,0},area});
            return;
        }
        auto const painted = sample ? timer->elapsed_us() : 0;
        auto const d = private_raster
            ? Blink_window::copy_changes(dst, pixels, row, row, area.h, !presented)
            : Blink_window::Damage { 0, area.h, area.h };
        if (d.rows)
            gui.framebuffer.refresh({{0,int(d.first)},{area.w,d.past - d.first}});
        if (sample) {
            auto const end = timer->elapsed_us();
            ++presented;
            Genode::log("PRESENT frame=", presented, " rows=", d.rows,
                        " first=", d.rows ? d.first : 0u, " past=", d.past,
                        " raster_us=", painted - start, " publish_us=", end - painted);
#ifdef FLEET_HEAP
            if (presented == 1) sample_heap("presented");
#endif
            if (presented == 1 || presented == 12) {
                report_chromium_pool();
#ifdef FLEET_CAPACITY
                capacity_sample(env, presented == 1 ? "first" : "twelfth");
#endif
            }
        }
    }

    void fail(Failure const &f) {
        Genode::error("local document: ", f.what);
        env.parent().exit(1);
    }

    // Only packaged local applications receive these channels. Match
    // Genode::Reporter and js_service including the terminating byte.
    static constexpr size_t report_bytes = 4096;
    struct Subscription {
        Window &owner;
        char const *label;
        Genode::Attached_rom_dataspace rom;
        Genode::Signal_handler<Subscription> signal {owner.env.ep(), *this,
                                                     &Subscription::update};
        void update() {
            Libc::with_libc([&] {
                try {
                    rom.update();
                    if (!rom.valid()) return;
                    auto data = rom.local_addr<char const>();
                    auto limit = rom.size() < report_bytes ? rom.size() : report_bytes;
                    auto end = static_cast<char const *>(memchr(data, 0, limit));
                    if (!end) {
                        // The networked child may submit arbitrary data.
                        if (strcmp(label, "offer") == 0) return;
                        throw Failure {"invalid report length"};
                    }
                    if (data == end) return;
                    // The ROM route selects the topic. Never let the browser's
                    // JSON supply fields in the envelope for another service.
                    blink_state(label, data, size_t(end - data));
                    owner.paint();
                } catch (Failure const &f) { owner.fail(f); }
            });
        }
        Subscription(Window &w, char const *name)
        : owner(w), label(name), rom(w.env, name) {
            rom.sigh(signal);
            signal.local_submit();
        }
    };
    Genode::Constructible<Subscription> state, metrics, notice, result, offer;
    Genode::Constructible<Genode::Reporter> outgoing, evaluate;

    void send(Genode::Constructible<Genode::Reporter> &out, char const *s, size_t n) {
        if (!out.constructed() || n >= report_bytes || memchr(s, 0, n)) {
            Genode::error("invalid or unrouted panel request");
            return;
        }
        std::string const bytes(s, n);
        Genode::Const_byte_range_ptr record(bytes.c_str(), bytes.size() + 1);
        if (out->generate(record) == Genode::Buffer_error::EXCEEDED)
            Genode::error("panel Report buffer exceeded");
    }

    Blink_callbacks callbacks {
        this,
        [] (void *, char const *s) { Genode::log("blink ", s); },
        [] (void *p, char const *s, size_t n) {
            auto &w = *static_cast<Window *>(p);
            w.send(w.evaluate, s, n);
        },
        [] (void *p, char const *s, size_t n) {
            auto &w = *static_cast<Window *>(p);
            if (w.notebook) {
                if (!w.application->send(std::string(s,n))) Genode::error("notebook request refused");
            } else w.send(w.outgoing, s, n);
        }
    };

    Genode::Signal_handler<Window> input {env.ep(), *this, &Window::on_input};

    void changed() {
        closing = gui.window().convert<bool>(
            [] (Gui::Rect rect) { return !rect.valid(); },
            [] (Gui::Undefined) { return false; });
        if (closing) on_input();
    }
    Genode::Signal_handler<Window> info {env.ep(), *this, &Window::changed};

    void on_input() {
        Libc::with_libc([&] {
            try {
                gui.input.for_each_event([&](Input::Event const &e) {
#ifdef FLEET_PAGE_ACTIVITY
                    if (studio && raster.constructed() &&
                        activity.input(e,surface(),size_t(area.w)*area.h*4)) return;
#endif
#ifdef FLEET_PRESSURE
                    bool handled=false;
                    e.handle_press([&](Input::Keycode k,Input::Codepoint) {
                        if (studio && k==Input::KEY_F6) { reclaim(); handled=true; }
                    });
                    if (handled) return;
#endif
                    if (!closing) dispatch(e);
                });
                if (closing) {
                    blink_stop();
                    Genode::log("blink closing ", role.c_str());
                    env.parent().exit(0);
                    return;
                }
                paint();
            } catch (Failure const &f) { fail(f); }
        });
    }

    Window(Libc::Env &e, bool integrated) : env(e), desktop(integrated) {
        Genode::log("blink starting ", role.c_str(), " ", area.w, "x", area.h);
        auto const bytes = size_t(area.w)*area.h*sizeof(uint32_t);
        if (fb.size() < bytes)
            throw Failure {"short GUI mapping"};
#ifdef FLEET_RECLAIM_TEST
        if (workbench) test_chromium_reclaim(env);
#endif
#ifdef FLEET_PAGER_TEST
        if (workbench) Table_pages::controls(env);
#endif
        if (studio && private_raster) raster.construct(env.ram(), env.rm(), bytes);
        if (notebook) application.construct(env,*this);
        else if (panel || notes) {
            outgoing.construct(env, "request");
            outgoing->enabled(true);
        }
        if (panel) {
            evaluate.construct(env, "evaluate");
            evaluate->enabled(true);
        }
        auto html = read("/index.html");
        if (!blink_start(&callbacks, html.data(), html.size(), "/icudtl.dat",
                         "/blink_resources.pak", area.w, area.h))
            throw Failure {"renderer startup"};
        if (studio) watch.construct(env,*this);
        if (notebook) {
            timer.construct(env);
            timer->sigh(pulse);
            // Bound idle DOM timer jitter to a quarter of Monitor's 1 s sample.
            // No view request or paint unless a scheduled callback asks for one.
            timer->trigger_periodic(studio ? 250000 : 1000000);
        } else if (panel || notes) state.construct(*this, "state");
        if (panel) {
            metrics.construct(*this, "metrics");
            notice.construct(*this, "notice");
            result.construct(*this, "result");
            if (desktop) offer.construct(*this, "offer");
        } else if (!notes) {
            // A native-to-JS round trip also exercises the retained context.
            blink_state("ready", "null", 4);
        }
        gui.enqueue<Gui::Session::Command::Title>(view.id(),
            Gui::Title(studio ? "Studio" : notes ? "Notes" : panel ? "Workspace" : "Counter ", panel || notes ? "" : role.c_str()));
        view.geometry({{0,0},area});
        paint();
        gui.input.sigh(input);
        if (notes) gui.info_sigh(info);
        Genode::log("blink first frame ", role.c_str());
    }
};
}

void Libc::Component::construct(Libc::Env &env)
{
#ifdef FLEET_PAGED_TABLES
    Table_pages::instance(env);
#endif
    init_chromium_pool(env);
    Libc::with_libc([&] {
        bool desktop = false, atlas = false;
        env.with_config([&] (Genode::Node const &config) {
            desktop = config.attribute_value("desktop", false);
            atlas = config.attribute_value("atlas", false);
        });
        try {
            // The package selects Atlas. Only the shell receives its Gui and
            // layout routes, even though all windows map this executable.
            if (atlas) return Atlas::start(env);
            static Local::Window window(env, desktop);
        }
        catch (Local::Failure const &f) {
            Genode::error("local document: ", f.what);
            env.parent().exit(1);
        }
    });
}

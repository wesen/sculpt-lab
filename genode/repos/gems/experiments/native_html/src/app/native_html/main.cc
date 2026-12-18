/*
 * One trusted HTML document per Genode component.
 * Script execution and input run on the same entrypoint.
 */
#include <libc/component.h>
#include <base/attached_dataspace.h>
#include <gui_session/connection.h>
#include <v8.h>
#include <libplatform/libplatform.h>
#include <cstdio>
#include <memory>
#include "page.h"

namespace Native {

constexpr int W = 464, H = 480;
constexpr Gui::Area area { W, H };

struct Failure { const char *what; };

static std::string read_file(const char *path)
{
    std::unique_ptr<FILE, decltype(&fclose)> file(fopen(path, "rb"), fclose);
    if (!file) throw Failure {path};
    std::string data;
    char buffer[4096];
    while (size_t n = fread(buffer, 1, sizeof(buffer), file.get()))
        data.append(buffer, n);
    if (ferror(file.get()) || data.empty()) throw Failure {path};
    return data;
}

struct Engine {
    std::unique_ptr<v8::Platform> platform;
    std::unique_ptr<v8::ArrayBuffer::Allocator> allocator;
    v8::Isolate *isolate { nullptr };
    v8::Global<v8::Context> context;

    v8::Local<v8::String> str(const char *s) {
        return v8::String::NewFromUtf8(isolate, s).ToLocalChecked();
    }
    void start() {
        Genode::log("native V8 ", v8::V8::GetVersion());
        // The standalone lite build already makes jitless read-only and true.
        v8::V8::SetFlagsFromString("--single-threaded");
        platform = v8::platform::NewSingleThreadedDefaultPlatform();
        if (!v8::V8::InitializeICU("/icudtl.dat")) throw Failure {"ICU data"};
        v8::V8::InitializePlatform(platform.get());
        v8::V8::Initialize();
        allocator.reset(v8::ArrayBuffer::Allocator::NewDefaultAllocator());
        v8::Isolate::CreateParams params;
        params.array_buffer_allocator = allocator.get();
        isolate = v8::Isolate::New(params);
        v8::Isolate::Scope scope(isolate);
        v8::HandleScope handles(isolate);
        context.Reset(isolate, v8::Context::New(isolate));
    }
    void stop() {
        context.Reset();
        isolate->Dispose();
        v8::V8::Dispose();
        v8::V8::DisposePlatform();
        platform.reset();
    }

    template<typename Fn> void run(Fn fn) {
        v8::Isolate::Scope scope(isolate);
        v8::HandleScope handles(isolate);
        auto ctx = context.Get(isolate);
        v8::Context::Scope entered(ctx);
        v8::TryCatch errors(isolate);
        if (fn(ctx)) return;
        if (errors.HasCaught()) {
            v8::String::Utf8Value message(isolate, errors.Exception());
            Genode::error("script: ", static_cast<char const *>(*message));
        }
        throw Failure {"script execution"};
    }
    void load(const char *output, const char *amount, const char *program) {
        auto host = read_file("/host.js");
        run([&](auto ctx) {
            auto set = [&](const char *key, v8::Local<v8::Value> value) {
                return ctx->Global()->Set(ctx, str(key), value).FromMaybe(false);
            };
            if (!set("initialOutput", str(output)) || !set("initialAmount", str(amount)) ||
                !set("innerWidth", v8::Integer::New(isolate, W)) ||
                !set("innerHeight", v8::Integer::New(isolate, H))) return false;
            for (const char *source : {host.c_str(), program}) {
                v8::Local<v8::Script> script;
                if (!v8::Script::Compile(ctx, str(source)).ToLocal(&script) ||
                    script->Run(ctx).IsEmpty()) return false;
            }
            return true;
        });
    }
    void update(const char *action, std::string (&fields)[4]) {
        run([&](v8::Local<v8::Context> ctx) {
            auto call = [&](const char *name, int argc, v8::Local<v8::Value> *args) {
                v8::Local<v8::Value> f;
                if (!ctx->Global()->Get(ctx,str(name)).ToLocal(&f) || !f->IsFunction())
                    return v8::MaybeLocal<v8::Value>();
                return f.As<v8::Function>()->Call(ctx, ctx->Global(), argc, args);
            };
            if (action) {
                v8::Local<v8::Value> key = str(action);
                if (call("activate", 1, &key).IsEmpty()) return false;
            }
            v8::Local<v8::Value> values;
            if (!call("displayed",0,nullptr).ToLocal(&values) || !values->IsArray()) return false;
            for (unsigned i=0; i<4; ++i) {
                v8::Local<v8::Value> value;
                if (!values.As<v8::Array>()->Get(ctx,i).ToLocal(&value) || !value->IsString())
                    return false;
                v8::String::Utf8Value text(isolate, value);
                if (!*text) return false;
                fields[i].assign(*text, text.length());
            }
            return true;
        });
    }
};

static std::string escaped(std::string const &s)
{
    std::string result;
    for (char c : s) {
        if (c == '&') result += "&amp;";
        else if (c == '<') result += "&lt;";
        else if (c == '>') result += "&gt;";
        else result += c;
    }
    return result;
}

struct Main {
    Libc::Env &env;
    std::string role = read_file("/role");
    std::string font = read_file("/Vera.ttf");
    Gui::Connection gui {env};
    Genode::Dataspace_capability buffer() {
        gui.buffer({.area = area, .alpha = false});
        return gui.framebuffer.dataspace();
    }
    Genode::Attached_dataspace fb {env.rm(), buffer()};
    Screen screen {W,H,fb.local_addr<uint32_t>()};
    Engine js;
    document::ptr page;
    Gui::Top_level_view view {gui};
    element::ptr nodes[4], button;
    std::string previous[4];
    bool ctrl = false, closing = false;
    int mx = -1, my = -1;
    Genode::Signal_handler<Main> input {env.ep(),*this,&Main::on_input};

    void paint(const char *action) {
        std::string fields[4];
        js.update(action,fields);
        for (unsigned i=0; i<4; ++i) {
            if (previous[i] == fields[i]) continue;
            page->append_children_from_string(*nodes[i],escaped(fields[i]).c_str(),true);
            previous[i] = fields[i];
        }
        page->render(W);
        position clip {0,0,W,H};
        page->draw(0,0,0,&clip);
        gui.framebuffer.refresh({{0,0},area});
        Genode::log("native ",role.c_str()," count=",fields[1].c_str(),
                    " amount=",fields[2].c_str()," status=",fields[3].c_str());
    }

    void press(Input::Keycode k) {
        using namespace Input;
        if (k==KEY_LEFTCTRL || k==KEY_RIGHTCTRL) ctrl = true;
        if (ctrl && k==KEY_Q) { closing=true; return; }
        if (k==KEY_ENTER || k==KEY_KPENTER) paint("enter");
        if (k==KEY_BACKSPACE) paint("backspace");
        if (k>=KEY_1 && k<=KEY_0) {
            char digit[] = {"1234567890"[k-KEY_1], 0};
            paint(digit);
        }
        if (k==BTN_LEFT && button->get_placement().is_point_inside(mx,my))
            paint("button");
    }
    void on_input() {
        Libc::with_libc([&] {
            try {
                gui.input.for_each_event([&](Input::Event const &e) {
                    if (closing) return;
                    if (e.focus_leave() || e.key_release(Input::KEY_LEFTCTRL) ||
                        e.key_release(Input::KEY_RIGHTCTRL)) ctrl = false;
                    e.handle_absolute_motion([&](int x,int y) { mx=x; my=y; });
                    e.handle_press([&](auto key, auto) { press(key); });
                });
                if (closing) {
                    js.stop();
                    Genode::log("native closing ",role.c_str());
                    env.parent().exit(0);
                }
            } catch (Failure const &f) { Genode::error(f.what); env.parent().exit(1); }
        });
    }

    explicit Main(Libc::Env &e) : env(e) {
        if (!stbtt_InitFont(&screen.face,(unsigned char const *)font.data(),0))
            throw Failure {"Vera.ttf"};
        auto html = read_file("/index.html");
        page = document::createFromString(html, &screen);
        if (!page || screen.script.empty()) throw Failure {"missing page script"};
        auto find = [&](const char *selector) {
            auto node = page->root()->select_one(selector);
            if (!node) throw Failure {selector};
            return node;
        };
        nodes[0] = find("#size"); nodes[1] = find("#count");
        nodes[2] = find("input"); nodes[3] = find("#events");
        button = find("button");
        find("form");
        std::string initial;
        nodes[1]->get_text(initial);
        js.start();
        js.load(initial.c_str(),nodes[2]->get_attr("value",""),screen.script.c_str());
        gui.enqueue<Gui::Session::Command::Title>(view.id(),Gui::Title("Counter ", role.c_str()));
        view.geometry({{0,0},area});
        paint(nullptr);
        gui.input.sigh(input);
        Genode::log("native loaded ",role.c_str());
    }
};
}

void Libc::Component::construct(Libc::Env &env)
{
    Libc::with_libc([&] {
        try { static Native::Main app(env); }
        catch (Native::Failure const &f) { Genode::error(f.what); env.parent().exit(1); }
    });
}

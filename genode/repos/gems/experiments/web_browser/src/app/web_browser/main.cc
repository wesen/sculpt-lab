/*
 * One GUI session, one RAM-backed Chromium profile, one web viewport.
 * Genode stays on its own side of Chromium's -fno-exceptions build boundary.
 */
#include <base/attached_dataspace.h>
#include <gui_session/connection.h>
#include <libc/component.h>
#include "pool.h"
#include <os/reporter.h>
#include <cstring>
#include <util/string.h>

#include "browser_api.h"

namespace {

using Pixel = Genode::uint32_t;

struct Window
{
    Libc::Env &env;
    bool const desktop;
    // Match the browser and side-by-side Sculpt layouts.
    Gui::Area const area = desktop ? Gui::Area {1024,992} : Gui::Area {960,640};
    Genode::Constructible<Genode::Reporter> proposal { };
    Gui::Connection gui { env };
    Gui::Top_level_view view { gui };

    Genode::Dataspace_capability buffer()
    {
        gui.buffer({ .area = area, .alpha = false });
        return gui.framebuffer.dataspace();
    }

    Genode::Attached_dataspace fb { env.rm(), buffer() };
    bool closed = false;
    int x = -1, y = -1;

    void changed()
    {
        closed = gui.window().convert<bool>(
            [] (Gui::Rect rect) { return !rect.valid(); },
            [] (Gui::Undefined) { return false; });
    }

    Genode::Signal_handler<Window> info { env.ep(), *this, &Window::changed };

    static void drain_input(void *context, void *receiver,
                            void (*receive)(void *, Browser_event))
    {
        Window &win = *static_cast<Window *>(context);
        if (win.closed) {
            receive(receiver, { Browser_event::Quit, 0, 0, 0, 0, 0, 0 });
            return;
        }
        using E = Browser_event;
        win.gui.input.for_each_event([&] (Input::Event const &e) {
            auto send = [&] (E::Type type, unsigned key = 0, unsigned cp = 0,
                             int dx = 0, int dy = 0) {
                receive(receiver, { type, win.x, win.y, dx, dy, key, cp });
            };
            if (e.focus_leave()) send(E::Blur);
            if (e.focus_enter()) send(E::Focus);
            e.handle_absolute_motion([&] (int x, int y) {
                win.x = x;
                win.y = y;
                send(E::Move);
            });
            e.handle_wheel([&] (int dx, int dy) { send(E::Wheel, 0, 0, dx, dy); });
            e.handle_press([&] (Input::Keycode key, Genode::Codepoint cp) {
                if (key == Input::BTN_LEFT) send(E::Down);
                else if (key < Input::BTN_MOUSE || key == Input::KEY_UNKNOWN)
                    send(E::Key_down, key, cp.valid() ? cp.value : 0);
            });
            e.handle_release([&] (Input::Keycode key) {
                if (key == Input::BTN_LEFT) send(E::Up);
                else if (key < Input::BTN_MOUSE) send(E::Key_up, key);
            });
        });
    }

    static void present(void *context, void const *pixels, unsigned width,
                        unsigned height, size_t stride, unsigned top)
    {
        Window &win = *static_cast<Window *>(context);
        size_t const row = win.area.w * sizeof(Pixel);
        if (win.closed || !pixels || width != win.area.w || top > win.area.h ||
            !height || height > win.area.h - top || stride < row ||
            stride > SIZE_MAX / height || win.fb.size() < row * win.area.h)
            return;
        auto *src = static_cast<unsigned char const *>(pixels);
        auto *dst = win.fb.local_addr<unsigned char>() + top * row;
        for (unsigned i = 0; i < height; ++i)
            Genode::memcpy(dst + i * row, src + i * stride, row);
        win.gui.framebuffer.refresh({ { 0, int(top) }, { width, height } });
    }

    static bool offer(void *context, char const *bytes, size_t extent)
    {
        Window &win = *static_cast<Window *>(context);
        // Reporter has a single 4096-byte buffer, including the terminator.
        if (!win.proposal.constructed() || !bytes || !extent || extent > 4096 ||
            bytes[extent - 1] || memchr(bytes, 0, extent - 1))
            return false;
        Genode::Const_byte_range_ptr record(bytes, extent);
        if (win.proposal->generate(record) == Genode::Buffer_error::EXCEEDED)
            return false;
        Genode::log("web_browser offered page bytes=", extent);
        return true;
    }

    int run()
    {
        if (desktop) {
            proposal.construct(env, "offer");
            proposal->enabled(true);
        }
        gui.enqueue<Gui::Session::Command::Title>(view.id(), Gui::Title("Web"));
        view.geometry({ { 0, 0 }, area });
        gui.info_sigh(info);
        Browser_view const callbacks { this, area.w, area.h, drain_input,
                                       present, desktop ? offer : nullptr };
        return browser_main(&callbacks);
    }
};

} // namespace

void Libc::Component::construct(Libc::Env &env)
{
    init_chromium_pool(env);
    Libc::with_libc([&] {
        bool desktop = false;
        env.with_config([&] (Genode::Node const &config) {
            desktop = config.attribute_value("desktop", false);
        });
        static Window window { env, desktop };
        int const result = window.run();
        Genode::log("web_browser stopped, result=", result);
        env.parent().exit(result);
    });
}

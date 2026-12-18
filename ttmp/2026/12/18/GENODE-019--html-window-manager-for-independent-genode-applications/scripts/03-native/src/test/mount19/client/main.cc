#include <base/component.h>
#include <base/attached_dataspace.h>
#include <gui_session/connection.h>
#include <slot.h>

using namespace Genode;

struct Client {
    // Deliberately request the same session suffix as the privileged shell.
    Gui::Connection gui;
    Gui::Area const size { W, H };
    Dataspace_capability buffer() {
        gui.buffer({.area = size, .alpha = false});
        return gui.framebuffer.dataspace();
    }
    Attached_dataspace fb;
    Gui::View_id const id { 1 };
    Signal_handler<Client> input;
    int x = -1, y = -1;
    unsigned count = 0;

    void paint() {
        for (unsigned i = 0; i < W * H; ++i)
            fb.local_addr<uint32_t>()[i] = INK + count;
        gui.framebuffer.refresh({{0,0}, size});
    }
    void receive() {
        gui.input.for_each_event([&] (Input::Event const &ev) {
            ev.handle_absolute_motion([&] (int a, int b) { x = a; y = b; });
            if (!ev.key_press(Input::BTN_LEFT)) return;
            log("MOUNT19 click ", x, ",", y, " count=", ++count);
            if (x != DX || y != DY) { error("MOUNT19 FAIL misrouted"); return; }
            if (count == 3) gui.destroy_view(id);
            else paint();
        });
    }
    Client(Env &env) : gui(env, "decorator"), fb(env.rm(), buffer()),
                       input(env.ep(), *this, &Client::receive) {
        gui.input.sigh(input);
        paint();
        gui.view(id, {.title = {"Notes"}, .rect = {{0,0},size}, .front = true});
    }
};

void Component::construct(Env &env) { static Client client(env); }

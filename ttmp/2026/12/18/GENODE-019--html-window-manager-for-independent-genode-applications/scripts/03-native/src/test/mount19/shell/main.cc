#include <base/component.h>
#include <base/attached_rom_dataspace.h>
#include <gui_session/connection.h>
#include <slot.h>

using namespace Genode;

struct Shell {
    Gui::Connection decor, layout;
    Attached_rom_dataspace list, requests;
    Gui::Area const size { SW, SH };
    Dataspace_capability buffer() {
        Gui::Session_client rpc(decor.cap());
        if (rpc.buffer({.area=size,.alpha=false}) != Gui::Session::Buffer_result::OUT_OF_RAM)
            error("MOUNT19 FAIL unexpected initial quota");
        else log("MOUNT19 refused unfunded buffer");
        decor.buffer({.area = size, .alpha = false});
        return decor.framebuffer.dataspace();
    }
    Attached_dataspace fb;
    Gui::View_id const desk { 1u << 31 };
    Gui::View_id slot { 0 };
    using Result = Gui::Session::Associate_result;
    Signal_handler<Shell> change;
    bool mounted = false;

    void update() {
        list.update();
        bool found = false;
        list.node().for_each_sub_node("window", [&] (Node const &win) {
            unsigned const id = win.attribute_value("id", 0u);
            auto label = win.attribute_value("label", String<80>());
            log("MOUNT19 registry id=", id, " label=", label);
            if (label != "mount_client -> decorator" ||
                win.attribute_value("width", 0u) != W ||
                win.attribute_value("height", 0u) != H) return;
            found = true;
            if (mounted) return;
            Gui::Session_client rpc(decor.cap());
            slot = Gui::View_id{id};
            if (rpc.associate(slot,{}) != Result::OK ||
                rpc.associate(slot,{}) != Result::INVALID) {
                error("MOUNT19 FAIL duplicate check");
                return;
            }
            constexpr unsigned n = Gui::Session::Command_buffer::MAX_COMMANDS;
            for (unsigned i=0; i<n; ++i)
                decor.enqueue<Gui::Session::Command::Front>(desk);
            log("MOUNT19 duplicate rejected, queued ",n," commands before placement");
            decor.enqueue<Gui::Session::Command::Geometry>(slot, Gui::Rect{{X,Y},{W,H}});
            decor.enqueue<Gui::Session::Command::Front>(slot);
            decor.execute();
            mounted = true;
            log("MOUNT19 mounted A id=", id, " at ", X, ",", Y);
        });
        if (mounted && !found) {
            decor.destroy_view(slot);
            if (Gui::Session_client(decor.cap()).associate(slot,{}) != Result::INVALID)
                error("MOUNT19 FAIL stale handle accepted");
            else log("MOUNT19 stale handle rejected");
            mounted = false;
            log("MOUNT19 removed");
        }
    }
    Shell(Env &env) : decor(env,"decorator"), layout(env,"layouter"),
        list(env,"window_list"), requests(env,"focus_request"), fb(env.rm(),buffer()),
        change(env.ep(), *this, &Shell::update) {
        for (unsigned i = 0; i < SW * SH; ++i)
            fb.local_addr<uint32_t>()[i] = PAPER;
        decor.view(desk, {.title = {"desk"}, .rect = {{0,0},size}, .front = true});
        decor.framebuffer.refresh({{0,0},size});
        log("MOUNT19 shell painted once");
        list.sigh(change);
        update();
    }
};

void Component::construct(Env &env) { static Shell shell(env); }

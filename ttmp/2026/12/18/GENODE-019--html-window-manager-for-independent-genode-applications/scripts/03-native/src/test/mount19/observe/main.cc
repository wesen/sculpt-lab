#include <base/component.h>
#include <base/attached_dataspace.h>
#include <capture_session/connection.h>
#include <event_session/connection.h>
#include <timer_session/connection.h>
#include <slot.h>

using namespace Genode;

void Component::construct(Env &env)
{
    static Timer::Connection timer(env);
    static Capture::Connection screen(env);
    static Event::Connection events(env);
    screen.buffer({.px = {SW,SH}, .mm = {}, .viewport = {{0,0},{SW,SH}}});
    static Attached_dataspace ds(env.rm(), screen.dataspace());
    auto at = [&] (int x, int y) { return ds.local_addr<uint32_t>()[y*SW+x] & 0xffffffu; };
    for (unsigned step = 0; step <= 3; ) {
        timer.msleep(16);
        screen.capture_at({0,0});
        unsigned const expected = step == 3 ? unsigned(PAPER) : INK + step;
        if (at(X+DX,Y+DY) != expected) continue;
        for (int y = 0; y < SH; ++y)
            for (int x = 0; x < SW; ++x) {
                bool inside = x >= X && x < X+W && y >= Y && y < Y+H;
                if (at(x,y) != (inside ? expected : unsigned(PAPER))) {
                    error("MOUNT19 FAIL pixel ", x, ",", y, " got ", Hex(at(x,y)));
                    return;
                }
            }
        log("MOUNT19 frame ", step, " verified ", SW*SH, " pixels");
        if (step++ == 3) break;
        events.with_batch([&] (auto &batch) {
            if (step == 1) {
                // Last pixel above the slot belongs to the shell.
                batch.submit(Input::Absolute_motion{X+DX,Y-1});
                batch.submit(Input::Press{Input::BTN_LEFT});
                batch.submit(Input::Release{Input::BTN_LEFT});
            }
            batch.submit(Input::Absolute_motion{X+DX,Y+DY});
            batch.submit(Input::Press{Input::BTN_LEFT});
            batch.submit(Input::Release{Input::BTN_LEFT});
        });
    }
    log("MOUNT19 PASS");
}

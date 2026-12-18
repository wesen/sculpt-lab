/* A native, independently resizable client with a persistent drawing surface. */
#include <base/component.h>
#include <base/attached_dataspace.h>
#include <gui_session/connection.h>

using namespace Genode;

struct Sketch : Noncopyable {
    Env &env;
    Gui::Connection gui {env};
    Gui::Area const canvas {1920,1080};
    Gui::Area size {560,360};
    Dataspace_capability buffer() {
        gui.buffer({.area=canvas,.alpha=false});
        return gui.framebuffer.dataspace();
    }
    Attached_dataspace fb {env.rm(),buffer()};
    uint32_t *pixels() { return fb.local_addr<uint32_t>(); }
    Gui::Top_level_view view {gui};
    Signal_handler<Sketch> input {env.ep(),*this,&Sketch::events};
    Signal_handler<Sketch> info {env.ep(),*this,&Sketch::resize};
    int x=0,y=0;
    bool down=false;
    void clear() {
        for (unsigned j=0; j<canvas.h; j++)
            for (unsigned i=0; i<canvas.w; i++)
                pixels()[j*canvas.w+i] = (i%20==10 && j%20==10) ? 0xa2aba0 : 0xfffcf4;
        gui.framebuffer.refresh({{0,0},size});
    }
    void mark(int a,int b) {
        for (int j=b-2; j<=b+2; ++j)
            for (int i=a-2; i<=a+2; ++i)
                if (unsigned(i)<size.w && unsigned(j)<size.h)
                    pixels()[j*canvas.w+i]=0x226555;
    }
    void events() {
        gui.input.for_each_event([&] (Input::Event const &e) {
            e.handle_absolute_motion([&] (int a,int b) {
                if (down) {
                    int n=max(a>x?a-x:x-a,b>y?b-y:y-b);
                    for (int k=1; k<=n; ++k) mark(x+(a-x)*k/n,y+(b-y)*k/n);
                }
                x=a; y=b;
            });
            if (e.key_press(Input::BTN_LEFT)) { down=true; mark(x,y); log("SKETCH pen ",x,",",y); }
            if (e.key_release(Input::BTN_LEFT) || e.focus_leave()) down=false;
            if (e.key_press(Input::KEY_DELETE)) { clear(); log("SKETCH clear"); }
        });
        gui.framebuffer.refresh({{0,0},size});
    }
    void resize() {
        gui.window().with_result([&] (Gui::Rect r) {
            if (!r.valid()) { log("SKETCH close"); env.parent().exit(0); return; }
            if (r.area==size || r.area.w>canvas.w || r.area.h>canvas.h) return;
            size=r.area;
            view.area(size);
            gui.framebuffer.refresh({{0,0},size});
            log("SKETCH accepted ",size);
        }, [] (Gui::Undefined) { });
    }
    Sketch(Env &env) : env(env) {
        clear();
        view.area(size);
        gui.input.sigh(input);
        gui.info_sigh(info);
    }
};

void Component::construct(Env &env) { static Sketch sketch(env); }

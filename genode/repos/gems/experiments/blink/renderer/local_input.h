#pragma once
#include <input/event.h>
#include <cstdio>
#include <memory>
#include <string>
#include <cstring>
#include "document.h"

namespace Local {
struct Failure { char const *what; };

static std::string read(char const *path)
{
    std::unique_ptr<FILE, decltype(&fclose)> file(fopen(path, "rb"), fclose);
    if (!file) throw Failure {path};
    std::string data;
    char block[4096];
    while (size_t n = fread(block, 1, sizeof(block), file.get()))
        data.append(block, n);
    if (ferror(file.get()) || data.empty()) throw Failure {path};
    return data;
}

static unsigned unicode(Input::Keycode key, Input::Codepoint cp)
{
    using namespace Input;
    switch (key) {
    case KEY_ENTER: case KEY_KPENTER: return 13;
    case KEY_BACKSPACE: return 8;
    case KEY_TAB: return 9;
    case KEY_ESC: return 27;
    case KEY_LEFT: return BLINK_KEY_LEFT;
    case KEY_RIGHT: return BLINK_KEY_RIGHT;
    case KEY_UP: return BLINK_KEY_UP;
    case KEY_DOWN: return BLINK_KEY_DOWN;
    case KEY_HOME: return BLINK_KEY_HOME;
    case KEY_END: return BLINK_KEY_END;
    case KEY_DELETE: return BLINK_KEY_DELETE;
    default: return cp.valid() ? cp.value : 0;
    }
}

struct Document_input {
    int x = 0, y = 0;
    bool pressed = false, ctrl = false, closing = false;
    unsigned held[Input::KEY_MAX + 1] {};
    void dispatch(Input::Event const &event) {
        using namespace Input;
        if (event.focus_leave()) {
            if (pressed) blink_pointer(x, y, false);
            pressed = ctrl = false;
            memset(held, 0, sizeof(held));
            blink_focus(false);
        }
        if (event.focus_enter()) blink_focus(true);
        event.handle_absolute_motion([&](int px, int py) {
            x = px; y = py;
            blink_pointer(x, y, pressed);
        });
        event.handle_press([&](Keycode key, Codepoint cp) {
            if (key == BTN_LEFT) { blink_pointer(x, y, pressed = true); return; }
            if (key == KEY_LEFTCTRL || key == KEY_RIGHTCTRL) { ctrl = true; return; }
            if (ctrl && key == KEY_Q) { closing = true; return; }
            if (key == KEY_UNKNOWN || unsigned(key) > KEY_MAX) return;
            unsigned const code = unicode(key, cp);
            if (code) blink_key(held[key] = code, true);
        });
        event.handle_repeat([&](Codepoint cp) {
            blink_key(cp.value, true);
            blink_key(cp.value, false);
        });
        event.handle_release([&](Keycode key) {
            if (key == BTN_LEFT) { blink_pointer(x, y, pressed = false); return; }
            if (key == KEY_LEFTCTRL || key == KEY_RIGHTCTRL) ctrl = false;
            if (unsigned(key) <= KEY_MAX && held[key]) {
                blink_key(held[key], false);
                held[key] = 0;
            }
        });
    }
};
}

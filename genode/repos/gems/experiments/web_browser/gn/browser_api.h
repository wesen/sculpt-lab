// This header crosses the Chromium and Genode C++ compiler configurations.
// All pointers are borrowed until browser_main returns. Callbacks run on the
// browser UI thread. Pixels are BGRA with a byte stride and a top-left origin.
#ifndef GENODE_BROWSER_BROWSER_API_H_
#define GENODE_BROWSER_BROWSER_API_H_

#include <stddef.h>
#include <stdint.h>

struct Browser_event {
    enum Type { Move, Down, Up, Wheel, Key_down, Key_up, Focus, Blur, Quit };
    Type type;
    int x, y;
    int dx, dy;
    unsigned key;        // Genode keycode (Linux evdev numbering)
    uint32_t character;  // Unicode from the configured guest keyboard layout
};

struct Browser_view {
    void *context;
    unsigned width, height;
    void (*drain_input)(void *, void *receiver, void (*receive)(void *, Browser_event));
    void (*present)(void *, const void *, unsigned width, unsigned height,
                    size_t stride, unsigned top);
    // Only the integrated image supplies this Report. The byte count includes
    // the terminating NUL and the data remains borrowed for this one call.
    bool (*offer)(void *, const char *, size_t);
};

extern "C" int browser_main(const Browser_view *);
#endif

/* One local document per component, all calls on its owning libc entrypoint. */
#ifndef GENODE_BLINK_DOCUMENT_H
#define GENODE_BLINK_DOCUMENT_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

struct Blink_callbacks {
  void *user;
  void (*log)(void *, const char *);
  void (*publish)(void *, const char *, size_t);
  void (*request)(void *, const char *, size_t);
};

/* Printable Unicode, Backspace (8), Tab (9), Enter (13), Escape (27).
 * Special keys start at the first integer above Unicode's U+10FFFF. */
enum Blink_special_key {
  BLINK_KEY_LEFT = 0x110000,
  BLINK_KEY_RIGHT,
  BLINK_KEY_UP,
  BLINK_KEY_DOWN,
  BLINK_KEY_HOME,
  BLINK_KEY_END,
  BLINK_KEY_DELETE
};

/* Trusted, self-contained UTF-8 HTML. The resource path names
 * blink_resources.pak with blink_strings_en-US.pak in the same directory.
 * Fontconfig reads /etc/fonts/fonts.conf and the fonts it names.
 * All callback strings are borrowed
 * for the duration of the call. Deliver replies later via blink_state().
 * Both blink_start() and blink_paint() return 1 on success. */
int blink_start(const struct Blink_callbacks *, const char *html, size_t length,
                const char *icu_path, const char *resources_path,
                int width, int height);
void blink_pump(void);
#ifdef FLEET_HEAP
struct Fleet_heap_sample;
int blink_heap_sample(struct Fleet_heap_sample *);
#ifdef FLEET_PRESSURE
int blink_low_memory(void);
void blink_reclaim(void);
#endif
#endif
/* Writable XRGB8888 buffer, width and height as supplied to blink_start(). */
int blink_paint(void *pixels, size_t stride_bytes);
/* Supply the current left button state on motion as well as transitions. */
void blink_pointer(int x, int y, int pressed);
void blink_key(unsigned codepoint, int pressed);
void blink_focus(int focused);
/* genode.onstate(topic, text) in the document's main world. The component
 * provides the terminated ROM label, the publisher supplies only the value. */
void blink_state(const char *topic, const char *text, size_t length);
void blink_stop(void);

#ifdef __cplusplus
}
#endif

#endif

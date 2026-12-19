/* Only injected into a diagnostic pool.cc. No absolute addresses in the recording. */
#include <base/log.h>
#include <base/mutex.h>
#include <util/string.h>
extern "C" void genode_code_trace(char const *name, void *addr,
                                   unsigned long len, unsigned long value)
{
    static Genode::Mutex mutex;
    Genode::Mutex::Guard guard(mutex);
    static unsigned long base = 0, length = 0, step = 0;
    auto at = reinterpret_cast<unsigned long>(addr);
    if (!Genode::strcmp(name,"reserve")) {
        base = at;
        length = len;
    }
    if (!length || at < base || at-base >= length) return;
    Genode::log("CODE_REQ i=", ++step, " op=", name, " off=", at-base,
                " len=", len, " arg=", value);
    if (!Genode::strcmp(name,"Free")) length = 0;
}

#ifdef GENODE_CODE_TEST
#include "07-lifetime.h"
#endif

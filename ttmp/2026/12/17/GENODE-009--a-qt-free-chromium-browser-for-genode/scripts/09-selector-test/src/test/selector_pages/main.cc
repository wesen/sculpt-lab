/* Verify one word on every x86-64 base page across the old selector limit. */
#include <base/attached_ram_dataspace.h>
#include <base/component.h>
#include <base/log.h>

using namespace Genode;

void Component::construct(Env &env)
{
    constexpr size_t page_bytes = 4096;
    constexpr size_t bytes      = 192 * 1024 * 1024;
    constexpr size_t pages      = bytes / page_bytes;
    constexpr size_t stride     = page_bytes / sizeof(uint32_t);
    log("selector probe starting, pages=", pages);

    /* Repeat after detach and release to cover selector recycling. */
    for (unsigned pass = 1; pass <= 2; ++pass) {
        Attached_ram_dataspace ds(env.ram(), env.rm(), bytes);
        volatile uint32_t *words = ds.local_addr<uint32_t>();
        auto pattern = [pass] (size_t page) {
            return uint32_t((pass << 24) | page);
        };
        for (size_t i = 0; i < pages; ++i)
            words[i * stride] = pattern(i);
        log("selector probe wrote ", pages, " pages, pass=", pass);

        for (size_t i = 0; i < pages; ++i) {
            if (words[i * stride] != pattern(i)) {
                error("selector probe FAIL, pass=", pass, " page=", i);
                env.parent().exit(1);
                return;
            }
        }
        log("selector probe verified ", pages, " pages, pass=", pass);
    }
    log("selector probe PASS");
    env.parent().exit(0);
}

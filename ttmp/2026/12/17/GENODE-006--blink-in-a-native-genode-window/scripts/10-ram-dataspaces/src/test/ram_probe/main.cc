/* Verify rounding, denial and a 512 MiB physical allocation, without mapping it. */
#include <base/component.h>
#include <base/log.h>
#include <pd_session/pd_session.h>

using namespace Genode;

void Component::construct(Env &env)
{
    auto check = [&] (size_t requested, size_t expected) {
        auto result = env.pd().alloc_ram(requested);
        return result.convert<bool>(
            [&] (Ram_dataspace_capability const &cap) {
                size_t const actual = env.pd().ram_size(cap);
                log("RAM probe live requested=", requested, " actual=", actual);
                env.pd().free_ram(cap);
                return actual == expected;
            },
            [] (Alloc_error) { return false; });
    };

    constexpr size_t pool = 512 * 1024 * 1024;
    log("RAM probe begin");
    if (!env.pd().alloc_ram(0).failed() || !check(4097, 8192) || !check(pool, pool)) {
        error("RAM probe FAIL");
        env.parent().exit(1);
        return;
    }
    log("RAM probe PASS");
    env.parent().exit(0);
}

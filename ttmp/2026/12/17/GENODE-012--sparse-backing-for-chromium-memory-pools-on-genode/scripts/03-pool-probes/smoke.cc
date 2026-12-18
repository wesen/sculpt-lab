#include <base/component.h>
#include <base/log.h>
#include <pd_session/client.h>
#include <pool.h>

void Component::construct(Genode::Env &env)
{
    Genode::Pd_session_client pd(env.pd_session_cap());
    auto stats = [&] (char const *step) {
        auto const s = pd.stats();
        Genode::log("Pool ", step, " used=", s.ram.used.value, " limit=", s.ram.limit.value,
                    " caps=", s.caps.used.value, " caplimit=", s.caps.limit.value);
    };
    stats("begin");
    init_chromium_pool(env);
    constexpr unsigned long cap = 512UL << 20;
    unsigned long base = genode_pa_reserve(cap);
    if (!base || (base & (cap - 1))) { Genode::error("reservation failed"); return; }
    stats("reserved");
    if (genode_pa_set(base + 4096, 765*4096, 1) != 1) {
        Genode::error("commit failed");
        return;
    }
    for (unsigned i = 1; i <= 765; ++i)
        *reinterpret_cast<volatile unsigned char *>(base + 4096*i) = 1;
    stats("touched");
    if (genode_pa_zero(base, 4UL << 20) != 1) {
        Genode::error("decommit failed");
        return;
    }
    stats("decommitted");
    if (genode_pa_release(base, cap) != 1) { Genode::error("release failed"); return; }
    stats("released");
    Genode::log("Region pool PASS");
    env.parent().exit(0);
}

#include <base/component.h>
#include <base/log.h>
#include <base/attached_dataspace.h>
#include <rm_session/connection.h>
#include <region_map/client.h>
#include <pd_session/client.h>
using namespace Genode;

void Component::construct(Env &env)
{
    Rm_connection conn(env);
    Pd_session_client pd(env.pd_session_cap());
    constexpr unsigned long capacity = 2UL*512*1024*1024 - 4096;
    Region_map_client map(conn.create(capacity));
    Attached_dataspace outer(env.rm(), map.dataspace());
    Ram_dataspace_capability ds;
    pd.alloc_ram(2UL<<20).with_result(
        [&] (auto cap) { ds = cap; }, [] (auto) { });
    unsigned ram = 0, caps = 0;
    auto stats = [&] (unsigned pages) {
        auto const s = pd.stats();
        log("calibration pages=",pages," grants_ram=",ram," grants_caps=",caps,
            " limit=",s.ram.limit.value," used=",s.ram.used.value," caplimit=",s.caps.limit.value);
    };
    auto *mem = outer.local_addr<unsigned char volatile>();
    stats(0);
    for (unsigned i=0; i<1536; ++i) {
        for (;;) {
            auto const res = map.attach(ds, {
                .size=4096, .offset=(i%512)*4096, .use_at=true, .at=i*4096,
                .executable=false, .writeable=true });
            if (res.ok()) break;
            if (res == Region_map::Attach_error::OUT_OF_RAM) {
                conn.upgrade_ram(8192); ram += 8192;
            } else if (res == Region_map::Attach_error::OUT_OF_CAPS) {
                conn.upgrade_caps(1); ++caps;
            } else { error("calibration attach failed ", i); return; }
        }
        mem[4096*i] = 1;
        if (i==63 || i==255 || i==511 || i==764 || i==1535) stats(i+1);
    }
    for (unsigned i=0;i<1536;++i) map.detach(i*4096);
    pd.free_ram(ds);
    stats(0);
    log("Region pool PASS");
    env.parent().exit(0);
}

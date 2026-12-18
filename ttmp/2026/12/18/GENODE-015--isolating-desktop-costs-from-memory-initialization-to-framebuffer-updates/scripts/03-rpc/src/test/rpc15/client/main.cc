#include <base/component.h>
#include <base/connection.h>
#include <base/rpc_client.h>
#include <pd_session/pd_session.h>
#include <bench.h>
using namespace Genode;

// Serialize loads without the CPUID exits of trace/timestamp.h on x86 KVM.
// Ticks are guest TSC ticks. Stores need not drain to globally visible RAM.
static inline uint64_t tick()
{
    uint32_t lo, hi;
    asm volatile ("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return (uint64_t(hi) << 32) | lo;
}

static bool mapping(Env &env, Dataspace_capability ds, unsigned pages)
{
    auto const bytes = pages * Bench::page;
    uint64_t attach = 0, first = 0, warm = 0, detach = 0;
    for (unsigned i = 0; i < Bench::count; ++i) {
        void *ptr = nullptr;
        auto t0 = tick();
        env.rm().attach(ds, { .size=bytes, .offset=0, .use_at=true, .at=0x20000000,
                              .executable=false, .writeable=false }).with_result(
            [&] (Env::Local_rm::Attachment &a) { ptr=a.ptr; a.deallocate=false; },
            [&] (Env::Local_rm::Error) { error("attach failed"); });
        auto t1 = tick();
        if (!ptr) return false;
        auto read = [&] {
            unsigned sum = 0;
            auto p = static_cast<volatile unsigned const *>(ptr);
            for (unsigned j = 0; j < pages; ++j)
                sum += p[j * Bench::page / sizeof(*p)];
            return sum;
        };
        unsigned check = read();
        auto t2 = tick();
        unsigned again = read();
        auto t3 = tick();
        env.rm().detach(addr_t(ptr));
        auto t4 = tick();
        if (check != pages * (pages + 1) / 2 || again != check) return false;
        attach += t1 - t0;
        first += t2 - t1;
        warm += t3 - t2;
        detach += t4 - t3;
    }
    // The instrumented pager reports the fault count on this sentinel.
    bool sent = false;
    env.rm().attach(ds, { .size=Bench::page, .offset=0, .use_at=true, .at=0x20600000,
                          .executable=false, .writeable=false }).with_result(
        [&] (Env::Local_rm::Attachment &a) {
            sent = *static_cast<volatile unsigned const *>(a.ptr) == 1;
        },
        [&] (Env::Local_rm::Error) { error("sentinel attach failed"); });
    if (!sent) return false;
    log("RPC15 map bytes=", bytes, " n=", Bench::count, " attach=", attach,
        " first=", first, " warm=", warm, " detach=", detach);
    return true;
}

static bool measure(Env &env)
{
    Connection<Bench> conn(env, {}, Ram_quota { Bench::page }, {});
    auto cap = conn.cap();
    auto used = [&] { return env.pd().stats().caps.used.value; };
    unsigned const n = Bench::count;
    auto ds = cap.call<Bench::Rpc_fetch>(n);
    if (!ds.valid() || cap.call<Bench::Rpc_echo>(n) != n+1) return false;
    uint64_t floor = 0;
    for (unsigned i = 0; i < n; ++i) {
        auto t0 = tick();
        floor += tick() - t0;
    }
    cap.call<Bench::Rpc_empty>();
    auto empty_begin = tick();
    for (unsigned i = 0; i < n; ++i)
        cap.call<Bench::Rpc_empty>();
    auto empty_ticks = tick() - empty_begin;
    auto received = 0u;
    auto t0 = tick();
    for (unsigned i = 0; i < n; ++i)
        received += cap.call<Bench::Rpc_echo>(i);
    auto t1 = tick();
    if (received != n * (n+1) / 2) return false;
    Dataspace_capability refs[n];
    for (auto &ref : refs) ref=ds;
    for (auto &ref : refs) ref=Dataspace_capability();
    auto before = used();
    auto t2 = tick();
    for (auto &ref : refs) ref = cap.call<Bench::Rpc_fetch>(n);
    auto t3 = tick();
    for (auto &ref : refs) {
        if (!ref.valid() || !(ref == ds)) return false;
        ref = Dataspace_capability();
    }
    auto t4 = tick();
    for (unsigned i = 0; i < n; ++i)
        refs[i] = cap.call<Bench::Rpc_fetch>(i);
    auto t5 = tick();
    auto held = used();
    for (unsigned i = 0; i < n; ++i) {
        if (!refs[i].valid() || refs[i] == ds) return false;
        for (unsigned j = 0; j < i; ++j)
            if (refs[j] == refs[i]) return false;
    }
    for (auto &ref : refs) ref = Dataspace_capability();
    log("RPC15 ipc n=", n, " reader=", floor, " empty=", empty_ticks, " echo=", t1-t0,
        " repeat=", t3-t2, " fresh=", t5-t4);
    log("RPC15 quota before=", before, " held=", held, " released=", used());
    return mapping(env,ds,1) && mapping(env,ds,Bench::pages);
}

void Component::construct(Env &env)
{
    log(measure(env) ? "RPC15 done" : "RPC15 FAIL");
}

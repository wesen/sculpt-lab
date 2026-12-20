/* PC-only probe. Bind a link-time NOBITS range to an independent fault EP. */
#pragma once
#include <base/entrypoint.h>
#include <base/attached_ram_dataspace.h>
#include <base/mutex.h>
#include <region_map/client.h>
#include <rm_session/connection.h>
#include <pd_session/client.h>

namespace Table_pages {
using namespace Genode;
constexpr size_t page = 4096;
extern "C" unsigned char __tables_start[], __tables_end[];

static uint64_t ticks()
{
    unsigned lo, hi;
    asm volatile ("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return (uint64_t(hi) << 32) | lo;
}

static void require(bool ok, char const *step)
{
    if (!ok) {
        Genode::error("PAGER56 ", step);
        throw Genode::Exception();
    }
}

/* A single pager dispatches both the private test map and the real tables.
   Each map has one access context and one handler. The fault thread never
   needs Blink or libc to allocate a page. */
struct Service : Noncopyable {
    Env &env;
    Pd_session_client pd {env.pd_session_cap()};
    Rm_connection rm {env};
    Entrypoint ep {env, sizeof(addr_t)*2048, "table_fault", Affinity::Location()};
    Service(Env &e) : env(e) { }
};

template <size_t pages>
struct Range : Noncopyable {
    Service &s;
    Capability<Region_map> cap { s.rm.create(pages*page) };
    Region_map_client map {cap};
    Ram_dataspace_capability backing[pages] {};
    Attached_ram_dataspace *source = nullptr;
    Mutex mutex;
    unsigned reads = 0, writes = 0;
    uint64_t elapsed = 0;
    Signal_handler<Range> handler {s.ep,*this,&Range::handle};

    Range(Service &service) : s(service)
    {
        map.fault_handler(handler);
    }

    /* Destroy only after the outer mapping is gone and all clients stopped. */
    ~Range()
    {
        map.fault_handler({});
        s.rm.destroy(cap);
        for (auto &ds : backing) if (ds.valid()) s.pd.free_ram(ds);
    }

    void attach(Dataspace_capability ds, addr_t at, bool writable)
    {
        for (;;) {
            auto result = map.attach(ds, { .size=page, .offset=0, .use_at=true,
                .at=at, .executable=false, .writeable=writable });
            if (result.ok()) return;
            result.with_error([&] (Region_map::Attach_error e) {
                using Error = Region_map::Attach_error;
                if (e == Error::OUT_OF_RAM) s.rm.upgrade_ram(8192);
                else if (e == Error::OUT_OF_CAPS) s.rm.upgrade_caps(2);
                else require(false, "cannot attach page");
            });
        }
    }

    /* Last page is a read-only initialized template in the COW control. */
    void share(Attached_ram_dataspace &original)
    {
        Mutex::Guard guard(mutex);
        source = &original;
        attach(original.cap(), (pages-1)*page, false);
    }

    void handle()
    {
        using Type = Region_map::Fault::Type;
        Mutex::Guard guard(mutex);
        for (;;) {
            auto const f = map.fault();
            if (f.type == Type::NONE) return;
            auto const start = ticks();
            size_t i = f.addr / page;
            require(i < pages && (f.type == Type::READ || f.type == Type::WRITE),
                    "unexpected fault");
            bool const cow = source && i == pages-1;
            require(!backing[i].valid() && (!cow || f.type == Type::WRITE),
                    "repeated fault");
            s.pd.alloc_ram(page).with_result(
                [&] (Ram_dataspace_capability ds) { backing[i] = ds; },
                [] (auto) { require(false, "RAM grant denied"); });
            if (cow) {
                Attached_dataspace dest(s.env.rm(), backing[i]);
                Genode::memcpy(dest.local_addr<void>(), source->local_addr<void>(), page);
                map.detach(i*page);
            }
            attach(backing[i], i*page, true);
            if (f.type == Type::READ) ++reads;
            else ++writes;
            elapsed += ticks()-start;
        }
    }

    void report(char const *kind)
    {
        Mutex::Guard guard(mutex);
        log("PAGER56 ", kind, " pages=", pages, " reads=", reads, " writes=", writes,
            " bytes=", (reads+writes)*page, " handler_ticks=", elapsed);
    }
};

/* Six FFmpeg tables of size 2^n + 4, n=16..21. Each begins at a 32-byte
   alignment. Verify the resulting rounded size against the linked symbols. */
constexpr size_t count = ((1UL<<22) - (1UL<<16))/page + 1;
struct Tables : Noncopyable {
    Service service;
    Range<count> tables {service};
    Tables(Env &env) : service(env)
    {
        auto const base = addr_t(__tables_start);
        require(addr_t(__tables_end)-base == page*count, "unexpected linker layout");
        env.rm().attach(tables.map.dataspace(), { .size=page*count, .offset=0,
            .use_at=true, .at=base, .executable=false, .writeable=true }).with_result(
            [&] (auto &a) { require(addr_t(a.ptr)==base, "wrong table address");
                            a.deallocate = false; },
            [] (auto) { require(false, "table address unavailable"); });
        tables.report("installed");
    }
    ~Tables() { service.env.rm().detach(addr_t(__tables_start)); }
};

static Tables &instance(Env &env)
{
    static Tables t(env);
    return t;
}
#ifdef FLEET_PAGER_TEST
/* Isolated control in the fixture Relay process. The table contents are
   left to the application. A separate alias exercises a write fault. */
static void controls(Env &env)
{
    auto &s = instance(env).service;
    constexpr size_t n = ((1UL<<16) + sizeof(float) + page-1) / page;
    auto touch = [] (volatile unsigned char *p, size_t i) {
        require(p[i*page] == 0, "initial content");
        p[i*page] = unsigned(i+1);
        require(p[i*page] == i+1, "write lost");
    };
    auto exercise = [&] (char const *kind, volatile unsigned char *p) {
        auto a = ticks();
        touch(p, 0);
        touch(p, n-1);
        auto b = ticks();
        for (size_t i = 1; i+1 < n; ++i) touch(p,i);
        auto c = ticks();
        for (size_t i = 0; i < n; ++i)
            require(p[i*page] == i+1, "reread");
        log("TEST56 ", kind, " edge_ticks=", b-a, " fill_ticks=", c-b,
            " repeat_ticks=", ticks()-c);
    };
    {
        auto start = ticks();
        Attached_ram_dataspace ds(env.ram(), env.rm(), n*page);
        log("TEST56 eager setup_ticks=", ticks()-start);
        exercise("eager",ds.local_addr<unsigned char>());
    }
    {
        auto start = ticks();
        Range<n> r(s);
        Attached_dataspace a(env.rm(), r.map.dataspace());
        log("TEST56 lazy setup_ticks=", ticks()-start);
        exercise("lazy",a.local_addr<unsigned char>());
        r.report("anonymous");
        require(r.reads==n && !r.writes, "unexpected demand fault count");
    }
    {
        Attached_ram_dataspace original(env.ram(), env.rm(), page);
        auto *o = original.local_addr<unsigned char>();
        for (size_t i=0; i<page; ++i) o[i]=i%256;
        Range<1> r(s);
        r.share(original);
        Attached_dataspace a(env.rm(),r.map.dataspace());
        volatile unsigned char *p = a.local_addr<unsigned char>();
        require(p[0]==0 && p[1]==1, "template read");
        p[0]=17;
        for (size_t i=0; i<page; ++i)
            require(p[i]==(i ? i%256 : 17) && o[i]==i%256, "copy mismatch");
        r.report("cow");
        require(!r.reads && r.writes==1, "unexpected copy fault count");
    }
    /* In this probe only, touch both ends of the linked range before Blink
       starts. Restore the padding byte and keep the first table unchanged. */
    volatile unsigned char *p = __tables_start;
    require(p[0]==0, "first table");
    p[count*page-1] = 0;
    instance(env).tables.report("bounds");
    log("TEST56 PASS");
}
#endif
}

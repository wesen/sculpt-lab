/* Bind a link-time NOBITS range to the managed memory service. */
#pragma once
#include <sparse_memory.h>

namespace Table_pages {
using namespace Sparse_memory;
extern "C" unsigned char __tables_start[], __tables_end[];

/* Six FFmpeg tables of size 2^n + 4, n=16..21. Each begins at a 32-byte
   alignment. Verify the resulting rounded size against the linked symbols. */
constexpr size_t count = ((1UL<<22) - (1UL<<16))/page + 1;
struct Tables : Noncopyable {
    Sparse_memory::Service service;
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
    for (auto policy : {Policy::SHARED_ZERO,Policy::GROW}) {
        Range<n> r(s,policy);
        Attached_dataspace a(env.rm(),r.map.dataspace());
        volatile unsigned char *p=a.local_addr<unsigned char>();
        require(!p[0] && !p[(n-1)*page],"zero aliases");
        r.report("aliases");
        require(!r.live,"premature backing");
        p[0]=3;
        require(p[0]==3 && !p[(n-1)*page] && !*s.zero.local_addr<unsigned char>(),
                "shared source modified");
        p[(n-1)*page]=9;
        r.report("edges");
        require(r.live==2 && r.discard(0,1),"sparse edges");
        require(!p[0] && p[(n-1)*page]==9,"recommit or neighbor");
        r.report("reused");
    }
    for (auto policy : {Policy::PRIVATE,Policy::GROW}) {
        Range<n> r(s,policy);
        Attached_dataspace a(env.rm(),r.map.dataspace());
        volatile unsigned char *p=a.local_addr<unsigned char>();
        auto start=ticks();
        for (size_t i=0;i<n;++i) p[i*page]=i+1;
        auto populated=ticks();
        for (size_t i=0;i<n;++i) require(p[i*page]==i+1,"dense data");
        auto done=ticks();
        auto const *kind=policy==Policy::GROW ? "grow" : "single";
        r.report(kind);
        log("DENSE57 ",kind," populate=",populated-start," repeat=",done-populated);
        if (policy==Policy::GROW) {
            require(!r.discard(2,1) && r.discard(1,2),"release granularity");
            require(!p[page] && !p[2*page] && p[0]==1 && p[3*page]==4,"unit reuse");
            r.report("unit");
        }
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

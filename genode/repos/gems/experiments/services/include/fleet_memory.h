#pragma once

/* Include once, in the executable entry translation unit. The linker
 * exports malloc_conf only for the measured allocator configuration. */
#ifdef FLEET_TRIM
extern "C" {
    char const *malloc_conf = "narenas:1,tcache:false";
}
#endif

#ifdef FLEET_CAPACITY
#include <dlfcn.h>
static void capacity_sample(Genode::Env &env, char const *phase)
{
    using Control = int (*)(char const *, void *, size_t *, void *, size_t);
    auto ctl = reinterpret_cast<Control>(dlsym(RTLD_DEFAULT, "mallctl"));
    unsigned long long epoch=1;
    size_t len = sizeof(epoch);
    bool active = ctl && !ctl("epoch", &epoch, &len, &epoch, sizeof(epoch));
    auto value=[&](char const *name) -> size_t {
        size_t n=0, l=sizeof(n);
        return active && !ctl(name,&n,&l,nullptr,0) ? n : 0;
    };
    bool retain=false;
    size_t l = sizeof(retain);
    bool valid=active && !ctl("opt.retain",&retain,&l,nullptr,0);
    auto const stats = env.pd().stats();
    Genode::log("CAPACITY phase=",phase," pd=",stats.ram.used.value,
                " ctl=",unsigned(active), " retain=",valid?unsigned(retain):2u,
                " allocated=",value("stats.allocated")," active=",value("stats.active"),
                " mapped=",value("stats.mapped")," reserved=",value("stats.retained"));
}
#endif

#ifdef FLEET_HEAP
#include <fleet_heap_sample.h>
static void report_heap(Genode::Env &env, Fleet_heap_sample const &s, char const *phase)
{
    Genode::log("JSHEAP ", phase, " pd=", env.pd().stats().ram.used.value,
                " used=", s.used, " total=", s.total, " physical=", s.physical,
                " external=", s.external, " native=", s.native,
                " executable=", s.executable, " limit=", s.limit, " contexts=", s.contexts);
}
#endif

#pragma once
#include <sys/mman.h>
#include <stdlib.h>

static void capacity_test(Genode::Env &env)
{
    // One V8 page request, matching the observed 256 KiB launch grants.
    constexpr size_t n=256*1024;
    capacity_sample(env,"base");
    for (unsigned pass=0; pass<2; ++pass) {
        void *p=mmap(nullptr,n,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);
        if(p==MAP_FAILED) { Genode::error("capacity mapping"); return; }
        volatile unsigned char *bytes=static_cast<unsigned char *>(p);
        unsigned dirty=0;
        for (size_t i=0;i<n;i+=4096) { dirty+=bytes[i]; bytes[i]=1; }
        if (dirty) Genode::error("capacity zero check");
        capacity_sample(env,pass?"remap":"map");
        if(munmap(p,n)) Genode::error("capacity release");
        capacity_sample(env,pass?"unmap2":"unmap");
    }
    void *p=malloc(n);
    if(!p) { Genode::error("capacity allocation"); return; }
    static_cast<volatile unsigned char *>(p)[0]=1;
    capacity_sample(env,"malloc");
    free(p);
    capacity_sample(env,"free");
}

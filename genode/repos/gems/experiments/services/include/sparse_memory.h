/* PC base-hw managed mappings. Owners detach and stop clients before teardown. */
#pragma once
#include <base/entrypoint.h>
#include <base/attached_ram_dataspace.h>
#include <base/mutex.h>
#include <region_map/client.h>
#include <rm_session/connection.h>
#include <pd_session/client.h>

namespace Sparse_memory {
using namespace Genode;
constexpr size_t page = 4096;

static uint64_t ticks()
{
    unsigned lo, hi;
    asm volatile ("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return (uint64_t(hi) << 32) | lo;
}

static void require(bool ok, char const *step)
{
    if (!ok) {
        Genode::error("Sparse memory ", step);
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
    Entrypoint ep {env, sizeof(addr_t)*2048, "range_fault", Affinity::Location()};
    Attached_ram_dataspace zero {env.ram(),env.rm(),page};
    Service(Env &e) : env(e) { }
};

enum class Policy { PRIVATE, SHARED_ZERO, GROW };

template <size_t pages>
struct Range : Noncopyable {
    Service &s;
    Capability<Region_map> cap { s.rm.create(pages*page) };
    Region_map_client map {cap};
    Ram_dataspace_capability backing[pages] {};
    Policy const policy;
    /* Only the first index of a private unit owns a capability. */
    enum Kind : unsigned char { HOLE, ZERO, PRIVATE, TEMPLATE };
    Kind state[pages] {};
    size_t length[pages] {};
    size_t next = pages, width = 1, live = 0, released = 0;
    Attached_ram_dataspace *source = nullptr;
    Mutex mutex;
    unsigned reads = 0, writes = 0;
    uint64_t elapsed = 0;
    Signal_handler<Range> handler {s.ep,*this,&Range::handle};

    Range(Service &service, Policy p = Policy::PRIVATE) : s(service), policy(p)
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

    void attach(Dataspace_capability ds, addr_t at, bool writable, size_t n=1)
    {
        for (;;) {
            auto result = map.attach(ds, { .size=n*page, .offset=0, .use_at=true,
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
        require(state[pages-1]==HOLE, "template occupied");
        state[pages-1]=TEMPLATE;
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
            bool const cow = state[i]==TEMPLATE;
            bool const write = f.type == Type::WRITE;
            require(state[i]==HOLE || (write && (cow || state[i]==ZERO)),
                    "repeated fault");
            if (!write && policy!=Policy::PRIVATE) {
                state[i]=ZERO;
                attach(s.zero.cap(), i*page, false);
            } else {
                /* Double on adjacent writes, confined to one 64 KiB group.
                   A zero alias or a live neighbor terminates the run. */
                constexpr size_t group = 64*1024/page;
                size_t n=1;
                if (pages>1 && policy==Policy::GROW && next==i && state[i]==HOLE) {
                    auto limit = min(min(2*width,group-i%group),pages-i);
                    while (n<limit && state[i+n]==HOLE) ++n;
                }
                s.pd.alloc_ram(n*page).with_result(
                    [&] (Ram_dataspace_capability ds) { backing[i] = ds; },
                    [] (auto) { require(false, "RAM grant denied"); });
                if (cow) {
                    Attached_dataspace dest(s.env.rm(), backing[i]);
                    Genode::memcpy(dest.local_addr<void>(), source->local_addr<void>(), page);
                }
                if (state[i]!=HOLE) map.detach(i*page);
                length[i]=n;
                for (size_t k=i;k<i+n;++k) state[k]=PRIVATE;
                live+=n;
                next=i+n;
                width=n;
                attach(backing[i], i*page, true,n);
            }
            if (write) ++writes;
            else ++reads;
            elapsed += ticks()-start;
        }
    }

    /* Owner has quiesced this complete anonymous unit. A tail inside a
       larger allocation cannot be released independently. */
    bool discard(size_t i, size_t n)
    {
        Mutex::Guard guard(mutex);
        if (i>=pages || !n || length[i]!=n || (source && i+n==pages)) return false;
        map.detach(i*page);
        s.pd.free_ram(backing[i]);
        backing[i]={};
        length[i]=0;
        for (size_t k=i;k<i+n;++k) state[k]=HOLE;
        released+=n;
        live-=n;
        next=pages;
        return true;
    }

    void report(char const *kind)
    {
        Mutex::Guard guard(mutex);
        log("PAGER56 ", kind, " pages=", pages, " reads=", reads, " writes=", writes,
            " bytes=", live*page, " handler_ticks=", elapsed, " returned=", released*page);
    }
};

}

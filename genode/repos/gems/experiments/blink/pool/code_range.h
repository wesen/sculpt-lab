/* Sparse x86-64 V8 code window. Part of the native pool translation unit. */
#ifndef GENODE_BLINK_CODE_RANGE_H
#define GENODE_BLINK_CODE_RANGE_H

#include "code.h"

namespace {
using namespace Genode;
using Genode_code::Rights;
using Genode_code::Operation;
using Genode_code::Result;

template <size_t UNIT, bool executable>
struct Page_window : Noncopyable
{
    static constexpr size_t CAPACITY = Genode_code::capacity;
    static constexpr size_t PER_UNIT = UNIT / PAGE;
    using Outer = Local::Constrained_region_map;

    Pd_session_client pd;
    Rm_connection rm;
    Region_map_client map;
    Outer::Result window;
    addr_t start = 0, base = 0;
    size_t length = CAPACITY;

    struct Block {
        Ram_dataspace_capability ds { };
        unsigned live = 0;
    };
    Block blocks[CAPACITY / UNIT] { };
    struct Page {
        Rights mode = Rights::NONE;
        bool dirty = false; /* detached bytes that require clearing before reuse */
    };
    Page pages[CAPACITY / PAGE] { };
    size_t mapped = 0, backed = 0, returned = 0;

    Page_window(Env &env, size_t alignment)
    :
        pd(env.pd_session_cap()), rm(env), map(rm.create(CAPACITY + alignment - PAGE)),
        window(env.rm().attach(map.dataspace(), {
            .size = 0, .offset = 0, .use_at = false, .at = 0,
            .executable = executable, .writeable = true
        }))
    {
        window.with_result([&] (Outer::Attachment const &a) {
            start = addr_t(a.ptr);
            base = (start + alignment - 1) & ~(alignment - 1);
        }, [] (auto) { });
    }

    addr_t offset(size_t p) const { return base - start + p * PAGE; }

    bool attach(size_t p, Rights mode)
    {
        auto const &ds = blocks[p / PER_UNIT].ds;
        for (;;) {
            auto result = map.attach(ds, {
                .size = PAGE, .offset = p % PER_UNIT * PAGE,
                .use_at = true, .at = offset(p),
                .executable = mode == Rights::RX || mode == Rights::RWX,
                .writeable = mode == Rights::RW || mode == Rights::RWX
            });
            if (result.ok()) return true;
            /* Supply metadata only on demand. Same upgrade units as
             * Rm_connection::create in the Genode base API. */
            bool retry = false;
            result.with_error([&] (Region_map::Attach_error e) {
                if (e == Region_map::Attach_error::OUT_OF_RAM) {
                    rm.upgrade_ram(8 * 1024);
                    retry = true;
                } else if (e == Region_map::Attach_error::OUT_OF_CAPS) {
                    rm.upgrade_caps(2);
                    retry = true;
                }
            });
            if (!retry) return false;
        }
    }

    void reclaim(size_t index)
    {
        Block &b = blocks[index];
        if (b.live || !b.ds.valid()) return;
        pd.free_ram(b.ds);
        b.ds = { };
        backed -= UNIT;
        returned += UNIT;
        for (size_t p = index * PER_UNIT; p < (index + 1) * PER_UNIT; ++p)
            pages[p].dirty = false;
    }

    bool set(size_t p, Rights next)
    {
        Page &page = pages[p];
        if (page.mode == next) return true;
        Block &b = blocks[p / PER_UNIT];
        if (page.mode != Rights::NONE) {
            map.detach(offset(p));
            --b.live;
            mapped -= PAGE;
            page.mode = Rights::NONE;
            page.dirty = next == Rights::NONE;
        }
        if (next == Rights::NONE) {
            reclaim(p / PER_UNIT);
            return true;
        }
        if (!b.ds.valid()) {
            pd.alloc_ram(UNIT).with_result([&] (auto cap) { b.ds = cap; }, [] (auto) { });
            if (!b.ds.valid()) return false;
            backed += UNIT;
        }
        if (page.dirty) {
            /* A neighbor kept the dataspace alive across decommit. Never
             * clear through RX or grant execute before zero initialization. */
            if (!attach(p, Rights::RW)) return false;
            Genode::bzero(reinterpret_cast<void *>(base + p * PAGE), PAGE);
            page.dirty = false;
            if (next != Rights::RW) map.detach(offset(p));
            else {
                page.mode = next;
                ++b.live;
                mapped += PAGE;
                return true;
            }
        }
        if (!attach(p, next)) return false;
        page.mode = next;
        ++b.live;
        mapped += PAGE;
        return true;
    }

    bool change(size_t off, size_t size, Rights next)
    {
        for (size_t p = off / PAGE; p < (off + size) / PAGE; ++p) {
            if (!set(p, next)) {
                reclaim(p / PER_UNIT);
                return false;
            }
        }
        return true;
    }

    void sample() const
    {
#ifdef GENODE_CODE_TRACE
        Genode::log("CODE_RAM reserved=", length, " mapped=", mapped, " backed=", backed);
#endif
    }
};

using Code_range = Page_window<256UL << 10, true>; /* one V8 code page */

#ifdef FLEET_DATA
/* The observed Gin reservations range from 128 to 512 KiB. One fixed
   slot accommodates the largest and preserves all smaller alignments.
   Only the requested prefix of an occupied slot can be committed. */
struct Data_range : Page_window<64UL << 10, false>
{
    static constexpr size_t SLOT = 512UL << 10;
    size_t lengths[CAPACITY/SLOT] {};
    size_t reserved = 0, frees = 0, decommits = 0, count = 0;
    Data_range(Env &env) : Page_window(env, SLOT) { }

    void *reserve(size_t bytes)
    {
        if (start)
            for (size_t i=0; i<CAPACITY/SLOT; ++i)
                if (!lengths[i]) {
                    lengths[i]=bytes;
                    reserved+=bytes;
                    ++count;
                    return reinterpret_cast<void *>(base+i*SLOT);
                }
        return nullptr;
    }

    Result apply(Operation op, addr_t at, size_t bytes, Rights mode, size_t shorter)
    {
        if (at>=base+CAPACITY || (at<base && at+bytes<=base)) return Result::OTHER;
        if (at<base || !bytes || ((at | bytes | shorter) & (PAGE-1)))
            return Result::FAILED;
        size_t const off=at-base, local=off%SLOT;
        auto &len=lengths[off/SLOT];
        if (local>=len || bytes>len-local) return Result::FAILED;
        switch (op) {
        case Operation::DISCARD: /* advisory */
            return Result::OK;
        case Operation::SHRINK:
        case Operation::FREE:
            if (local || bytes!=len || shorter>=len) return Result::FAILED;
            if (!change(off+shorter,len-shorter,Rights::NONE)) return Result::FAILED;
            reserved-=len-shorter;
            if (!shorter) { ++frees; --count; }
            len=shorter;
            return Result::OK;
        case Operation::DECOMMIT:
            ++decommits;
            mode=Rights::NONE;
            break;
        case Operation::PROTECT:
        case Operation::RECOMMIT:
            if (mode==Rights::RX || mode==Rights::RWX) return Result::FAILED;
            break;
        }
        return change(off,bytes,mode) ? Result::OK : Result::FAILED;
    }
};
#endif

struct Code_state {
    Mutex mutex { };
    Env *env = nullptr;
    Constructible<Code_range> range { };
#ifdef FLEET_DATA
    Constructible<Data_range> data { };
#endif
};

Code_state &code_state()
{
    static Code_state s;
    return s;
}
} /* namespace */

#ifdef FLEET_DATA
extern "C" void *genode_v8_data(size_t bytes, size_t alignment)
{
    if (!bytes || bytes>Data_range::SLOT || bytes%PAGE ||
        alignment<PAGE || alignment>Data_range::SLOT || (alignment & (alignment-1)))
        return nullptr;
    try {
        Code_state &s=code_state();
        Mutex::Guard guard(s.mutex);
        if (!s.env) return nullptr;
        if (!s.data.constructed()) s.data.construct(*s.env);
        return s.data->reserve(bytes);
    } catch (...) { return nullptr; }
}
#endif

Genode_code::Result Genode_code::reserve(unsigned long length, unsigned long alignment, void **out)
{
    try {
        Code_state &s = code_state();
        Mutex::Guard guard(s.mutex);
        if (!s.env || s.range.constructed()) return Result::OTHER;
        if (length != capacity || alignment < PAGE || alignment > capacity ||
            (alignment & (alignment - 1))) return Result::FAILED;
        s.range.construct(*s.env, alignment);
        if (!s.range->start) {
            s.range.destruct();
            return Result::FAILED;
        }
        *out = reinterpret_cast<void *>(s.range->base);
        s.range->sample();
        return Result::OK;
    } catch (...) { return Result::FAILED; }
}

Genode_code::Result Genode_code::apply(Operation op, void *address, unsigned long length,
                                       Rights mode, unsigned long new_length)
{
    try {
        Code_state &s = code_state();
        Mutex::Guard guard(s.mutex);
        addr_t const at = addr_t(address);
        if (length > ~at) return Result::FAILED;
#ifdef FLEET_DATA
        if (s.data.constructed() && s.data->start) {
            auto const owner=s.data->apply(op,at,length,mode,new_length);
            if (owner!=Result::OTHER) return owner;
        }
#endif
        if (!s.range.constructed()) return Result::OTHER;
        auto &r = *s.range;
        if (at >= r.base + capacity || (at < r.base && at + length <= r.base))
            return Result::OTHER;
        size_t const off = at - r.base;
        if (off >= r.length || !length || length > r.length - off ||
            ((off | length | new_length) & (PAGE - 1))) return Result::FAILED;

#ifdef GENODE_CODE_TRACE
        /* Emit inside the same lock as the counters. Background compilation
         * can otherwise interleave two Gin requests before either returns. */
        char const *const names[] = { "SetPermissions", "Recommit", "Decommit",
                                      "DiscardSystem", "Release", "Free" };
        genode_code_trace(names[unsigned(op)], address, length,
                          op == Operation::SHRINK ? new_length : unsigned(mode));
#endif
        switch (op) {
        case Operation::DISCARD:
            /* V8 explicitly permits retaining data for this advisory call. */
            break;
        case Operation::SHRINK:
        case Operation::FREE:
            if (off || length != r.length || new_length >= length) return Result::FAILED;
            if (!r.change(new_length, length - new_length, Rights::NONE)) return Result::FAILED;
            r.length = new_length;
            break;
        case Operation::DECOMMIT:
        case Operation::PROTECT:
        case Operation::RECOMMIT:
            if (!r.change(off, length, mode)) return Result::FAILED;
            break;
        }
        r.sample();
        if (!r.length) s.range.destruct();
        return Result::OK;
    } catch (...) { return Result::FAILED; }
}
#endif

/* Genode x86-64 backing for Chromium's fixed, non-executable PA pool. */
#include "pool.h"

#include <base/attached_dataspace.h>
#include <base/env.h>
#include <base/mutex.h>
#include <pd_session/client.h>
#include <region_map/client.h>
#include <rm_session/connection.h>
#include <util/bit_array.h>
#include <util/reconstructible.h>
#include <util/string.h>

namespace {

using namespace Genode;

static_assert(sizeof(unsigned long) == 8);
constexpr unsigned long PAGE = 4096, SUPER = 2UL << 20, POOL = 512UL << 20;
/* Keep PA's virtual superpage layout independent of RAM allocation.
 * Four chunks per superpage cost at most 1,024 backing caps in a 512 MiB
 * pool. The Studio client retains about 1,398 slots after bootstrap. */
#ifdef FLEET_FINE_PA
/* Bounded desktop experiment. The full 512 MiB pool at this granularity
   exceeds the desktop cap budget. Keep the normal build at 512 KiB. */
constexpr unsigned long CHUNK = SUPER / 16;
#elif defined(BLINK_WINDOW_POOL)
constexpr unsigned long CHUNK = SUPER / 4;
#else
constexpr unsigned long CHUNK = SUPER;
#endif
constexpr unsigned long PAGES = POOL / PAGE, PER_CHUNK = CHUNK / PAGE;

/* The outer RM attachment is page-aligned. At most POOL - PAGE bytes of
 * leading padding are needed to align the interior to a whole pool. */
constexpr unsigned long WINDOW = 2 * POOL - PAGE;

struct Pool : Noncopyable
{
    Pd_session_client pd;
    Rm_connection rm;
    Region_map_client map;
    Attached_dataspace window;
    addr_t const start, base;

    /* One independent attachment per accessible page. Genode detaches an
     * entire attachment at once. Keeping them page-sized lets us remove a
     * suffix or an interior page without disturbing other threads' pages. */
    Bit_array<PAGES> mapped { };
    Ram_dataspace_capability backing[POOL / CHUNK] { };
    size_t returned = 0;
    bool active = false;

    explicit Pool(Env &env)
    :
        pd(env.pd_session_cap()), rm(env), map(rm.create(WINDOW)),
        window(env.rm(), map.dataspace()),
        start(addr_t(window.local_addr<void>())),
        base((start + POOL - 1) & ~(POOL - 1))
    {
        /* The x86-64 RM uses 8 KiB metadata slabs, one cap per block.
         * The probe needed 25 extra blocks' caps for 1536 attachments.
         * Supply two blocks per possible superpage before taking PA locks.
         * This transfers quota only. The RM allocates slabs as needed. */
        constexpr unsigned blocks = 2 * (POOL / SUPER);
        rm.upgrade({ Ram_quota { blocks * 8192UL }, Cap_quota { blocks } });
    }

    int ownership(addr_t address, size_t length) const
    {
        if (!active) return 0;
        if (length > ~address) return -1;
        if (address >= base + POOL || (address < base && address + length <= base))
            return 0;
        if (!length || address < base || address + length > base + POOL ||
            ((address | length) & (PAGE - 1)))
            return -1;
        return 1;
    }

    bool present(size_t page) const { return mapped.get(page, 1) == true; }

    addr_t at(size_t page) const { return base - start + page * PAGE; }

    bool attach(size_t page)
    {
        auto &ds = backing[page / PER_CHUNK];
        if (!ds.valid())
            pd.alloc_ram(CHUNK).with_result(
                [&] (auto const &cap) { ds = cap; }, [] (auto) { });
        if (!ds.valid()) return false;

        return map.attach(ds, {
            .size = PAGE, .offset = (page % PER_CHUNK) * PAGE,
            .use_at = true, .at = at(page), .executable = false, .writeable = true
        }).ok();
    }

    void free_unused(size_t first, size_t end)
    {
        for (size_t i = first / PER_CHUNK; i <= (end - 1) / PER_CHUNK; ++i) {
            auto &ds = backing[i];
            if (ds.valid() && mapped.get(i * PER_CHUNK, PER_CHUNK) == false) {
                pd.free_ram(ds);
                returned+=CHUNK;
                ds = Ram_dataspace_capability { };
            }
        }
    }

    bool enable(size_t first, size_t end)
    {
        /* Publish the bitmap only after the complete request succeeds.
         * On a denied allocation or attachment, the old bitmap identifies
         * exactly which attachments predate this call. */
        for (size_t p = first; p < end; ++p) {
            if (present(p) || attach(p)) continue;
            for (size_t q = first; q < p; ++q)
                if (!present(q)) map.detach(at(q));
            free_unused(first, p + 1);
            return false;
        }
        for (size_t p = first; p < end; ++p)
            if (!present(p)) (void)mapped.set(p, 1);
        return true;
    }

    void disable(size_t first, size_t end, bool discard_whole)
    {
        for (size_t p = first; p < end; ++p) {
            if (!present(p)) continue;
            /* A partially retained dataspace may be recommitted later.
             * Whole superpages are returned to the PD, which zeroes fresh
             * backing before handing it to a subsequent caller. */
            if (!discard_whole)
                Genode::bzero(reinterpret_cast<void *>(base + p * PAGE), PAGE);
            map.detach(at(p));
            (void)mapped.clear(p, 1);
        }
        free_unused(first, end);
    }
};

struct State
{
    Mutex mutex { };
    Constructible<Pool> pool { };
};

State &state()
{
    /* Native Genode components may start before global constructors. */
    static State instance;
    return instance;
}

/* C++ exceptions must stay on the Genode side of the PA boundary. */
template <typename T, typename Fn>
T locked(T failure, Fn const &fn)
{
    try {
        State &s = state();
        Mutex::Guard guard(s.mutex);
        return fn(s.pool);
    } catch (...) { return failure; }
}

} /* namespace */

#include "code_range.h"

void init_chromium_pool(Genode::Env &env)
{
#ifdef BLINK_WINDOW_POOL
    code_state().env = &env;
#endif
    locked(0, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed()) pool.construct(env);
        return 1;
    });
}

void report_chromium_pool()
{
#if defined(FLEET_NATIVE) && defined(BLINK_WINDOW_POOL)
    {
        auto &s = code_state();
        Mutex::Guard guard(s.mutex);
        Genode::log("CODE_BACKED ",s.range.constructed() ? s.range->backed : 0UL);
#ifdef FLEET_DATA
        if (s.data.constructed()) {
            auto const &d=*s.data;
            log("DATA59 count=",d.count," reserved=",d.reserved," mapped=",d.mapped,
                " backed=",d.backed," returned=",d.returned," frees=",d.frees,
                " decommits=",d.decommits);
        }
#endif
    }
#endif
    unsigned chunks = 0, supers = 0;
    if (locked(false, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed() || !pool->active) return false;
#ifdef FLEET_RECLAIM
        log("RET59 pa=",pool->returned," unit=",CHUNK);
#endif
        for (size_t i = 0; i < POOL / CHUNK; ++i)
            if (pool->backing[i].valid()) ++chunks;
        for (size_t i = 0; i < PAGES; i += SUPER / PAGE)
            if (pool->mapped.get(i, SUPER / PAGE) == true) ++supers;
        return true;
    }))
        Genode::log("PA backing_kib=", chunks * (CHUNK / 1024),
                    " whole_kib=", supers * (SUPER / 1024),
                    " chunks=", chunks, " supers=", supers);
}

extern "C" unsigned long genode_pa_reserve(unsigned long length)
{
    return locked(0UL, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed() || pool->active || length != POOL) return 0UL;
        pool->active = true;
        return pool->base;
    });
}

extern "C" int genode_pa_set(unsigned long address, unsigned long length, int accessible)
{
    return locked(-1, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed()) return 0;
        int const owned = pool->ownership(address, length);
        if (owned != 1) return owned;
        auto const first = (address - pool->base) / PAGE;
        auto const end = first + length / PAGE;
        if (accessible == 1) return pool->enable(first, end) ? 1 : -1;
        if (accessible != 0) return -1;
        pool->disable(first, end, false);
        return 1;
    });
}

extern "C" int genode_pa_zero(unsigned long address, unsigned long length)
{
    return locked(-1, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed()) return 0;
        int const owned = pool->ownership(address, length);
        if (owned != 1) return owned;
        if ((address | length) & (SUPER - 1)) return -1;
        auto const first = (address - pool->base) / PAGE;
        pool->disable(first, first + length / PAGE, true);
        return 1;
    });
}

extern "C" int genode_pa_release(unsigned long address, unsigned long length)
{
    return locked(-1, [&] (Constructible<Pool> &pool) {
        if (!pool.constructed()) return 0;
        int const owned = pool->ownership(address, length);
        if (owned != 1) return owned;
        if (address != pool->base || length != POOL) return -1;
        pool->disable(0, PAGES, true);
        pool.destruct();
        return 1;
    });
}

#ifdef FLEET_RECLAIM_TEST
#include "reclaim_test.h"
#endif

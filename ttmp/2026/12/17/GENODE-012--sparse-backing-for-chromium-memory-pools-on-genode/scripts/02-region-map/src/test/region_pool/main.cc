/* The production code is included here to install a test-only observer on
 * its managed RM. No test or fault-repair API is exported by the pool. */
#include <base/component.h>
#include <base/log.h>
#include <pool.cc>

namespace {

using namespace Genode;

struct Guard_probe : Entrypoint
{
    Region_map &region = state().pool->map;
    Signal_handler<Guard_probe> handler { *this, *this, &Guard_probe::handle };
    Mutex sync { };
    addr_t expected = 0;
    unsigned seen = 0;

    explicit Guard_probe(Env &env)
    :
        Entrypoint(env, sizeof(addr_t)*2048, "pool_fault", Affinity::Location())
    {
        region.fault_handler(handler);
    }

    ~Guard_probe()
    {
        region.fault_handler({ });
    }

    void handle()
    {
        Mutex::Guard lock(sync);
        auto const fault = region.fault();
        addr_t const page = state().pool->start + (fault.addr & ~(PAGE - 1));
        if (fault.type != Region_map::Fault::Type::READ || page != expected) {
            Genode::error("Region pool FAIL unexpected guard fault");
            return;
        }
        ++seen;
        if (genode_pa_set(page, PAGE, 1) != 1)
            Genode::error("Region pool FAIL could not resolve test fault");
    }

    bool test(addr_t page)
    {
        unsigned before;
        {
            Mutex::Guard lock(sync);
            expected = page;
            before = seen;
        }
        unsigned char const value = *reinterpret_cast<unsigned char volatile *>(page);
        /* If the hole was accidentally accessible, this read returns without a signal. */
        Mutex::Guard lock(sync);
        return value == 0 && seen == before + 1;
    }
};

unsigned char volatile &byte(addr_t address)
{
    return *reinterpret_cast<unsigned char volatile *>(address);
}

struct Failure { int line; };
#define CHECK(condition) do { if (!(condition)) throw Failure { __LINE__ }; } while (false)

/* Reuse one dataspace, so this measures RM metadata separately from PA
 * backing. Attach contiguous pages at the same granularity as pool.cc. */
void calibrate(Env &env)
{
    Rm_connection conn(env);
    Pd_session_client pd(env.pd_session_cap());
    Region_map_client map(conn.create(WINDOW));
    Attached_dataspace outer(env.rm(), map.dataspace());
    Ram_dataspace_capability ds;
    pd.alloc_ram(SUPER).with_result(
        [&] (auto const &cap) { ds = cap; }, [] (auto) { });
    CHECK(ds.valid());
    size_t ram = 0, caps = 0, pages = 0;
    auto *mem = outer.local_addr<unsigned char volatile>();
    auto attach = [&] {
        return map.attach(ds, {
            .size = PAGE, .offset = (pages % PER_SUPER) * PAGE,
            .use_at = true, .at = pages * PAGE,
            .executable = false, .writeable = true });
    };
    auto report = [&] {
        log("Calibration pages=", pages, " extra_ram=", ram, " extra_caps=", caps);
    };
    report();
    while (pages < 3 * PER_SUPER) {
        auto const res = attach();
        if (res == Region_map::Attach_error::OUT_OF_RAM) {
            conn.upgrade_ram(8192);
            ram += 8192;
        } else if (res == Region_map::Attach_error::OUT_OF_CAPS) {
            conn.upgrade_caps(1);
            ++caps;
        } else {
            CHECK(res.ok());
            mem[pages * PAGE] = 1;
            ++pages;
            if (pages == PER_SUPER || pages == 765 || pages == 3 * PER_SUPER) report();
        }
    }

    /* Repeat with exactly the pool's up-front donation. Measure the limit
     * without requesting more quota, and without faulting additional pages. */
    constexpr size_t blocks = 2 * (POOL / SUPER);
    CHECK(ram <= blocks * 8192 && caps <= blocks);
    conn.upgrade({ Ram_quota { blocks * 8192 - ram }, Cap_quota { blocks - caps } });
    ram = blocks * 8192;
    caps = blocks;
    while (pages < PAGES) {
        auto const res = attach();
        if (!res.ok()) {
            CHECK(res == Region_map::Attach_error::OUT_OF_RAM ||
                  res == Region_map::Attach_error::OUT_OF_CAPS);
            log("Calibration bound=",
                res == Region_map::Attach_error::OUT_OF_RAM ? "ram" : "caps");
            break;
        }
        ++pages;
    }
    report();
    while (pages) map.detach(--pages * PAGE);
    pd.free_ram(ds);
}

void exercise(Env &env)
{
    Pd_session_client pd(env.pd_session_cap());
    auto stats = [&] (char const *step) {
        auto const s = pd.stats();
        log("Pool ", step, " used=", s.ram.used.value, " limit=", s.ram.limit.value,
            " caps=", s.caps.used.value, " caplimit=", s.caps.limit.value);
    };
    constexpr addr_t page = 4096, super = 2UL << 20, length = 512UL << 20;
    stats("begin");
    CHECK(genode_pa_reserve(length) == 0);
    init_chromium_pool(env);
    CHECK(genode_pa_reserve(length - page) == 0);
    addr_t const base = genode_pa_reserve(length);
    CHECK(base && (base & (length - 1)) == 0);
    CHECK(genode_pa_reserve(length) == 0);
    CHECK(genode_pa_set(base - page, page, 1) == 0);
    CHECK(genode_pa_set(base + length, page, 1) == 0);
    CHECK(genode_pa_set(base - page, 2*page, 1) == -1);
    CHECK(genode_pa_set(base + length - page, 2*page, 1) == -1);
    CHECK(genode_pa_set(base + 1, page, 1) == -1);
    CHECK(genode_pa_set(base, 1, 1) == -1);
    CHECK(genode_pa_set(base, 0, 1) == -1);
    CHECK(genode_pa_set(base, page, 2) == -1);
    CHECK(genode_pa_set(~0UL - page + 1, 2*page, 1) == -1);
    CHECK(genode_pa_zero(base + page, super) == -1);
    CHECK(genode_pa_zero(base, page) == -1);
    CHECK(genode_pa_release(base, super) == -1);
    stats("reserved");

    /* Model PA's leading guard, metadata, internal guard and payload. */
    CHECK(genode_pa_set(base + page, page, 1) == 1);
    byte(base + page) = 17;
    CHECK(genode_pa_set(base + 4*page, 6*page, 1) == 1);
    byte(base + 4*page) = 99;
    byte(base + 7*page) = 88;
    byte(base + 9*page) = 77;
    CHECK(genode_pa_set(base + 7*page, 5*page, 1) == 1);
    CHECK(byte(base + 7*page) == 88 && byte(base + 9*page) == 77);
    byte(base + 11*page) = 56;
    CHECK(genode_pa_set(base + 10*page, 2*page, 0) == 1);
    CHECK(genode_pa_set(base + 7*page, page, 0) == 1);
    CHECK(byte(base + 4*page) == 99 && byte(base + 9*page) == 77);
    stats("one-superpage");

    {
        Guard_probe guard(env);
        CHECK(guard.test(base));
        CHECK(guard.test(base + 2*page));
        CHECK(guard.test(base + 7*page));
        CHECK(guard.test(base + 11*page));
        /* Keep an existing page, add a new one, then deny the next
         * superpage. Only the newly added page is rolled back. */
        CHECK(genode_pa_set(base + super - 2*page, page, 1) == 1);
        byte(base + super - 2*page) = 123;
        Ram_dataspace_capability held;
        size_t const available = pd.stats().ram.avail().value;
        CHECK(available > super);
        pd.alloc_ram(available - super/2).with_result(
            [&] (auto const &cap) { held = cap; }, [] (auto) { });
        CHECK(held.valid());
        int const denied = genode_pa_set(base + super - 2*page, 3*page, 1);
        pd.free_ram(held);
        CHECK(denied == -1 && byte(base + super - 2*page) == 123);
        CHECK(guard.test(base + super - page));
        log("Pool denied overlap rolled back");
        CHECK(byte(base + page) == 17 && byte(base + 4*page) == 99);
        log("Pool guard read faults=", unsigned(guard.seen));
    }
    CHECK(genode_pa_set(base + super - page, 2*page, 1) == 1);
    byte(base + super - page) = 33;
    byte(base + super) = 44;
    CHECK(genode_pa_set(base + length - page, page, 1) == 1);
    byte(base + length - 1) = 83;
    stats("three-superpages");

    CHECK(genode_pa_set(base + super, page, 0) == 1);
    CHECK(byte(base + super - page) == 33);
    CHECK(genode_pa_zero(base, 2*super) == 1);
    CHECK(byte(base + length - 1) == 83);
    stats("distant-only");
    CHECK(genode_pa_set(base + page, page, 1) == 1);
    CHECK(byte(base + page) == 0);
    CHECK(genode_pa_zero(base, length) == 1);
    stats("unreserved");

    /* Simulate 765 pages, the measured startup commitment. */
    CHECK(genode_pa_set(base + page, 765*page, 1) == 1);
    for (unsigned i = 1; i <= 765; ++i)
        byte(base + i*page) = static_cast<unsigned char>(i);
    for (unsigned i = 1; i <= 765; ++i)
        CHECK(byte(base + i*page) == static_cast<unsigned char>(i));
    stats("startup-765");
    CHECK(genode_pa_zero(base, 2*super) == 1);
    stats("reclaimed");
    /* Match the desktop's 18 MiB regular-pool occupancy at first paint. */
    constexpr addr_t regular = 18UL << 20;
    CHECK(genode_pa_set(base, regular, 1) == 1);
    for (addr_t i = 0; i < regular; i += page) {
        CHECK(byte(base + i) == 0);
        byte(base + i) = 77;
    }
    stats("regular-18MiB");
    CHECK(genode_pa_zero(base, regular) == 1);
    stats("regular-released");
    /* The ordinary x86-64 layout has a 16 KiB partition page at each
     * end. Model the regular-pool case with metadata in system page 1 and
     * a dense payload between them. Probe each uncommitted guard, undo
     * the test-only repair and keep the full working set alive. */
    {
        Guard_probe guards(env);
        constexpr unsigned count = 25; /* 50 MiB at 2 MiB per superpage */
        constexpr unsigned holes[] = { 0, 2, 3, 508, 509, 510, 511 };
        constexpr addr_t partition = 4 * page;
        auto tag = [] (unsigned i, unsigned p) {
            return static_cast<unsigned char>(1 + (i * 17 + p) % 255);
        };
        auto selected = [] (unsigned p) { return p == 1 || (p >= 4 && p < 508); };
        stats("dense-empty");
        for (unsigned i = 0; i < count; ++i) {
            addr_t const begin = base + i * super;
            CHECK(genode_pa_set(begin + page, page, 1) == 1);
            CHECK(genode_pa_set(begin + partition, super/2 - partition, 1) == 1);
            CHECK(genode_pa_set(begin + super/2, super/2 - partition, 1) == 1);
            for (unsigned p = 0; p < PER_SUPER; ++p) {
                if (!selected(p)) continue;
                CHECK(byte(begin + p*page) == 0);
                byte(begin + p*page) = tag(i, p);
            }
            for (unsigned p : holes) {
                CHECK(guards.test(begin + p*page));
                CHECK(genode_pa_set(begin + p*page, page, 0) == 1);
            }
            if (i == 14) stats("dense-30MiB");
            if (i == 19) stats("dense-40MiB");
            if (i == 24) stats("dense-50MiB");
        }
        for (unsigned i = 0; i < count; ++i)
            for (unsigned p = 0; p < PER_SUPER; ++p)
                if (selected(p)) CHECK(byte(base + i*super + p*page) == tag(i, p));
        CHECK(guards.seen == count * (sizeof(holes)/sizeof(holes[0])));
        log("Pool dense read faults=", unsigned(guards.seen));
        CHECK(genode_pa_zero(base + 15*super, 10*super) == 1);
        CHECK(byte(base + 14*super + 507*page) == tag(14, 507));
        stats("dense-shrink-30MiB");
        CHECK(genode_pa_zero(base, 15*super) == 1);
        stats("dense-released");

        /* Independently exhaust RM metadata by aliasing the existing DS
         * in unused alignment padding. Leave one partition page of slack
         * so the next request fails part way into the second superpage. */
        addr_t const edge = base + super - 2*page;
        CHECK(genode_pa_set(edge, page, 1) == 1);
        byte(edge) = 117;
        auto &pool = *state().pool;
        addr_t const padding = pool.at(0) >= length/2 ? 0 : pool.at(PAGES);
        unsigned aliases = 0;
        for (; aliases < length/(2*page); ++aliases) {
            auto const res = pool.map.attach(pool.backing[0], {
                .size = page, .offset = 0, .use_at = true,
                .at = padding + aliases*page, .executable = false, .writeable = true });
            if (res.ok()) continue;
            CHECK(res == Region_map::Attach_error::OUT_OF_CAPS ||
                  res == Region_map::Attach_error::OUT_OF_RAM);
            break;
        }
        CHECK(aliases >= partition/page && aliases < length/(2*page));
        log("Pool pressure aliases=", unsigned(aliases));
        for (unsigned i = 0; i < partition/page; ++i)
            pool.map.detach(padding + --aliases*page);
        stats("pressure-full");
        CHECK(genode_pa_set(edge, super + 2*page, 1) == -1);
        CHECK(byte(edge) == 117 && !pool.backing[1].valid());
        stats("pressure-rollback");
        while (aliases) pool.map.detach(padding + --aliases*page);
        CHECK(guards.test(edge + page));
        CHECK(genode_pa_set(edge, super + 2*page, 1) == 1);
        CHECK(byte(edge) == 117 && byte(edge + super + page) == 0);
        CHECK(genode_pa_zero(base, 2*super) == 1);
        stats("pressure-retry-freed");
    }
    CHECK(genode_pa_release(base, length) == 1);
    CHECK(genode_pa_set(base, page, 1) == 0);
    stats("released");

    init_chromium_pool(env);
    addr_t const again = genode_pa_reserve(length);
    CHECK(again && (again & (length - 1)) == 0);
    CHECK(genode_pa_set(again, page, 1) == 1 && byte(again) == 0);
    CHECK(genode_pa_release(again, length) == 1);
    stats("repeated");
}

} /* namespace */

void Component::construct(Genode::Env &env)
{
    try {
        exercise(env);
        calibrate(env);
        Genode::log("Region pool PASS");
        env.parent().exit(0);
    } catch (Failure f) {
        Genode::error("Region pool FAIL line ", f.line);
        env.parent().exit(1);
    }
}

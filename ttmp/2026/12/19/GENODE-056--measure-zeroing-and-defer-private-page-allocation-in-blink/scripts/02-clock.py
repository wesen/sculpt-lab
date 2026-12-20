"""Add elapsed TSC ticks around the entire clear operation in the private PC build."""
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
assert s.count('_clear_ds(ds);') == s.count('_trace("alloc", ds.size(), ds.trace_id);') == 1
s = s.replace('_clear_ds(ds);', '''auto ticks = [] () -> Genode::uint64_t {
        unsigned lo, hi;
        asm volatile ("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
        return (Genode::uint64_t(hi) << 32) | lo;
    };
    auto const before = ticks();
    _clear_ds(ds);
    auto const elapsed = ticks() - before;''')
s = s.replace('_trace("alloc", ds.size(), ds.trace_id);', '''_trace("alloc", ds.size(), ds.trace_id);
    if (_trace_pd.valid()) {
        Genode::log("ZERO56 ", _trace_pd, " ", ds.trace_id, " ", ds.size(), " ", elapsed);
    }''')
p.write_text(s)

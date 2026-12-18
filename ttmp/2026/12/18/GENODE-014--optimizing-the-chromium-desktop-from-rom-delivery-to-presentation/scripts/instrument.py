"""Generate an isolated Genode server from the checked-out implementation."""
from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
body = source.read_text()

def insert(anchor, addition):
    global body
    if body.count(anchor) != 1:
        raise ValueError(f"expected one source anchor {anchor}")
    body = body.replace(anchor, anchor + addition)

insert("Transfer_space::Element        _transfer_elem;", """
        /* The entrypoint serializes transfer creation and packet callbacks. */
        inline static unsigned next_id = 0;
        unsigned const trace_id = ++next_id;
        unsigned replies = 0;
        size_t copied = 0;
        bool const measured = _size > _raw_pkt.size();
""")
insert("_cached_rom.transfer = this;", """
            if (measured)
                log("PERF rom=begin transfer=", trace_id, " bytes=", _size,
                    " capacity=", _raw_pkt.size());
""")
insert("_seek = pkt_seek+n;", """
                ++replies;
                copied += n;""")
old = "if (completed())\n\t\t\t\t\t_cached_rom.seal();"
if body.count(old) != 1:
    raise ValueError("unexpected seal path")
target.write_text(body.replace(old, """if (completed()) {
                _cached_rom.seal();
                if (measured)
                    log("PERF rom=end transfer=", trace_id, " copied=", copied,
                        " packets=", replies);
            }"""))

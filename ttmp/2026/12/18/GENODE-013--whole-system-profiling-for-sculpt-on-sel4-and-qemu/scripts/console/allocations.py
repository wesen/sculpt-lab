"""Read recorded allocation evidence in the console's existing SQLite snapshot."""
import json
import re

# Only export the known numeric measurements, keyed to the actual launch.
WINDOW = re.compile(r"blink starting \w+ (?P<width>\d+)x(?P<height>\d+)")
PA = re.compile(r"PA backing_kib=(?P<backing_kib>\d+) whole_kib=\d+ chunks=(?P<chunks>\d+) supers=\d+")
PD = re.compile(r"MEM phase=(?P<phase>start|gui|raster|html|platform|document|frame1|frame12) "
                r"pd=(?P<pd>\d+) caps=(?P<caps>\d+) anon=(?P<anon>\d+) none=(?P<none>\d+) "
                r"file=(?P<file>\d+) maps=(?P<maps>\d+) unmaps=(?P<unmaps>\d+)")
SOURCE = re.compile(r"MAPSRC phase=(?P<phase>start|gui|raster|html|platform|document|frame1|frame12) "
                    r"owner=(?P<owner>v8|pa|base|skia|other) anon=(?P<anon>\d+) file=(?P<file>\d+) largest=(?P<largest>\d+)")
HEAP = re.compile(r"HEAP frame=(?P<frame>\d+) used=(?P<used>\d+) total=(?P<total>\d+) "
                  r"phys=(?P<phys>\d+) external=(?P<external>\d+) cpp=(?P<cpp>\d+) "
                  r"committed=(?P<committed>\d+) present=(?P<present>[01])")


def read_allocations(db, tables):
    result = dict(samples=[], signals=[], rds=[], requests=[])
    if "allocations" in tables:
        result["rds"] = [dict(r) for r in db.execute("""
            SELECT component, sum(allocs) AS allocs, sum(frees) AS frees,
                   sum(bytes*allocs) AS requested, sum(net_bytes) AS net
            FROM allocations GROUP BY component ORDER BY requested DESC""")]
    if "fleet_samples" not in tables:
        return result
    if "fleet_map_stacks" in tables:
        for row in db.execute("""SELECT m.*,e.us FROM fleet_map_stacks m
                                  JOIN events e ON m.event_id=e.id ORDER BY e.id"""):
            record = dict(row)
            result["requests"].append(describe_request(record))
    samples = {}
    for r in db.execute("SELECT * FROM fleet_samples ORDER BY id"):
        sample = samples[r["id"]] = dict(r, children=[])
        if "host" in tables:
            host = db.execute("SELECT us,rss FROM host WHERE us<=? ORDER BY us DESC LIMIT 1",
                              (r["end_us"],)).fetchone()
            if host:
                sample["host"] = dict(host)
    for r in db.execute("SELECT * FROM fleet_children ORDER BY sample,name"):
        samples[r["sample"]]["children"].append(dict(r))
    result["samples"] = list(samples.values())
    for r in db.execute("""
        SELECT e.id,e.us,e.line,e.component AS name,l.epoch
        FROM events AS e JOIN fleet_launch AS l
          ON e.component=l.app || '_ui' AND e.us >= l.start_us
         AND (l.retired_us IS NULL OR e.us < l.retired_us)
        WHERE e.line GLOB '*] blink starting *' OR e.line GLOB '*] PA backing_kib=*'
           OR e.line GLOB '*] MEM phase=*' OR e.line GLOB '*] HEAP frame=*'
           OR e.line GLOB '*] MAPSRC phase=*'
        ORDER BY e.id"""):
        prefix, _, body = r["line"].partition("] ")
        if prefix != "[init -> runtime -> fleet -> " + r["name"]:
            continue
        for kind, parser in (("window", WINDOW), ("pa", PA), ("pd", PD), ("heap", HEAP), ("source", SOURCE)):
            if m := parser.fullmatch(body):
                fields = {k: v if k in ("phase","owner") else int(v) for k, v in m.groupdict().items()}
                result["signals"].append(dict(kind=kind, name=r["name"], epoch=r["epoch"],
                                              us=r["us"], id=r["id"], **fields))
                break
    return result

NATIVE = {
    2: ("PartitionAlloc", "New RAM dataspace backing for Chromium’s native allocation pool."),
    3: ("V8 code backing", "RAM committed inside the sparse executable range."),
    4: ("Private raster", "Private pixels painted by Blink before copying to the GUI buffer.")
}

# Match frames, never the allocation size. The nearest stable subsystem is
# more informative than either the top-level application or the mmap wrapper.
SITES = [
    ("::CodeRange::InitReservation", "V8 code range", "Reserves a contiguous address interval for machine code."),
    ("::GCInfoTable::GCInfoTable", "C++ GC metadata", "Stores tracing and finalization metadata for garbage-collected types."),
    ("::PageBackend::TryAllocateNormalPageMemory", "C++ GC pages", "Provides pages for garbage-collected C++ objects."),
    ("::MemoryAllocator::AllocateReadOnlyPage", "V8 read-only pages", "Restores shared constants from the isolate snapshot."),
    ("::MemoryAllocator::AllocateAlignedMemory", "V8 heap pages", "Backs V8 heap chunks requested by the isolate."),
    ("InitializeICUWithFileDescriptor", "ICU data", "Maps the internationalization data file."),
    ("ui::DataPack::", "Resource packs", "Maps Blink resources and localized strings."),
    ("FT_Stream_Open", "FreeType font scan", "Reads font files while Fontconfig discovers available faces."),
    ("sk_fdmmap", "Skia file mapping", "Maps a file for Skia's stream reader."),
    ("MadvFreeDiscardableMemoryPosix", "Discardable cache", "Allocates purgeable storage for a Chromium cache.")
]


def stack_details(frames):
    site, note = next(((site, note) for pattern, site, note in SITES
                       if any(pattern in frame for frame in frames)),
                      ("Unclassified", "No known requesting frame in the captured stack."))
    chain = []
    for symbol in reversed(frames):
        symbol, sep, location = symbol.partition(" @ ")
        name = symbol.replace("(anonymous namespace)::", "").split("(")[0]
        name += sep + location
        if name and (not chain or name != chain[-1]):
            chain.append(name)
    return site, note, chain


def describe_request(record):
    site, note, chain = stack_details(json.loads(record.pop("frames")))
    tag = record.pop("anonymous")
    if tag in NATIVE:
        site, note = NATIVE[tag]
    origin = site if tag in NATIVE else ("Anonymous mmap" if tag else "File mmap")
    return dict(record,origin=origin,site=site,note=note,chain=chain)

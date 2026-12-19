#!/usr/bin/env python3
"""Symbolize fixture MAPTRACE events using the exact retained unstripped ELF."""
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

here = Path(__file__).resolve().parent
out = here.parent / "sources"
local = out / "local"
console = next(here.parents[2].glob("18/GENODE-013--*/scripts/console"))
sys.path.insert(0, str(console))
from server import files, read

name = sys.argv[1]
path = files()[name]
variant = sys.argv[2] if len(sys.argv)>2 else "stack"
assert variant in ("stack","half","flame")
elf = local/(variant+".elf")
summary = read(path, "summary", {})
assert summary["status"] == "recorded"
assert Path(summary["settings"]["image"]).resolve() == (local/(variant+".img")).resolve()

def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

assert digest(local/(variant+".img")) == (local/(variant+".sha256")).read_text().split()[0]
# Match the retained ELF to the staged image using the build's exact strip rules.
import tempfile
cross = Path("build/utils/usr/local/genode/tool/25.05/bin/genode-x86-")
with tempfile.TemporaryDirectory(dir=local) as tmp:
    target = Path(tmp)/"blink_window"
    debug = str(target)+".debug"
    subprocess.run([str(cross)+"objcopy","--only-keep-debug",elf,debug],check=True)
    subprocess.run([str(cross)+"strip","-o",target,elf],check=True)
    subprocess.run([str(cross)+"objcopy","--add-gnu-debuglink="+debug,target],check=True)
    expected, = [row.split()[0] for row in (local/(variant+"-inputs.sha256")).read_text().splitlines()
                 if row.endswith("/blink_window")]
    assert digest(target) == expected

request = re.compile(r"MAPTRACE i=(\d+) n=(\d+) a=([0-4]) cut=([01])(?: d=(\d+))?((?: [\da-fA-F]{1,8})*)")
more = re.compile(r"MAPMORE i=(\d+) from=(\d+) depth=(\d+)((?: [\da-fA-F]{1,8})+)")
pending = {}
done = re.compile(r"MAPTRACE captured=(\d+) total=(\d+)")
rows = []
complete = {}
with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
    for event, child, epoch, line in db.execute("""
        SELECT e.id,e.component,l.epoch,e.line FROM events e JOIN fleet_launch l
          ON e.component=l.app || '_ui' AND e.us >= l.start_us
         AND (l.retired_us IS NULL OR e.us<l.retired_us)
        WHERE e.line GLOB '*] MAPTRACE *' OR e.line GLOB '*] MAPMORE *' ORDER BY e.id"""):
        header, _, body = line.partition("] ")
        assert header == "[init -> runtime -> fleet -> " + child
        if m := more.fullmatch(body):
            key=child,epoch,int(m[1])
            depth,pcs=pending[key]
            assert int(m[2])==len(pcs) and int(m[3])==depth
            pcs.extend(int(x,16) for x in m[4].split())
            assert len(pcs)<=depth
            if len(pcs)==depth:
                del pending[key]
        elif m := done.fullmatch(body):
            complete[child,epoch] = tuple(map(int,m.groups()))
        else:
            m = request.fullmatch(body)
            if not m:
                raise ValueError("malformed trace event "+str(event))
            pcs=[int(x,16) for x in m[6].split()]
            if m[5]:
                depth=int(m[5])
                assert len(pcs)<=depth
                if len(pcs)<depth:
                    pending[child,epoch,int(m[1])]=depth,pcs
            rows.append(dict(event_id=event,name=child,epoch=epoch,idx=int(m[1]),bytes=int(m[2]),
                             anonymous=int(m[3]),truncated=int(m[4]),
                             pcs=pcs))
assert not pending, "missing MAPMORE continuation"

def source_frame(symbol, location):
    if variant != "flame" or "??" in location or not re.search(r":[1-9]\d*\b",location):
        return symbol
    path = location.split(" (discriminator")[0]
    for marker, root in [("/tree/","chromium/"),("/repos/","repos/"),("/out/gen/","gen/")]:
        if marker in path:
            path = root + path.split(marker,1)[1]
            break
    if path.startswith("/"):
        path = Path(path).name
    return symbol+" @ "+path

def symbolize(offsets):
    text = subprocess.check_output(["nm","-n",elf],text=True)
    base = int(re.search(r"^([a-f0-9]+) \w _prog_img_beg$",text,re.M)[1],16)
    text = subprocess.check_output(["addr2line","-C","-a","-f","-i","-e",elf],
                                   input="".join(hex(base+n)+"\n" for n in offsets),text=True)
    symbols = {}
    for block in re.split(r"(?m)^0x",text)[1:]:
        addr,*fields = block.splitlines()
        assert len(fields)%2==0
        symbols[int(addr,16)-base] = [source_frame(s,loc) for s,loc in zip(fields[::2],fields[1::2]) if s != "??"]
    return symbols

assert rows and complete and len(complete)==7
symbols = symbolize(sorted({pc for row in rows for pc in row["pcs"]}))
for row in rows:
    stack = [s for pc in row.pop("pcs") for s in symbols[pc]]
    row["frames"] = [s for s in stack if not s.startswith(
        ("__wrap_mmap", "probe_", "(anonymous namespace)::Stack_trace", "Calls::map",
         "void Genode::for_each_return_address", "Genode::for_each_return_address"))]
for (child,epoch),(logged,total) in complete.items():
    group = [r for r in rows if (r["name"],r["epoch"])==(child,epoch)]
    assert [r["idx"] for r in group] == list(range(logged)) and logged == total
    print(child,epoch,logged,"requests",sum(r["truncated"] for r in group),"truncated")
    print("largest",max(group,key=lambda r:r["bytes"])["bytes"])
print("\n".join(max(rows,key=lambda r:r["bytes"])["frames"])[:2100])
dest = out/("mapping-stacks.csv" if variant=="stack" else "half-mapping-stacks.csv")
if variant=="flame":
    dest = next(here.parents[1].glob("GENODE-052--*"))/"sources"/(name+"-stacks.csv")
with dest.open("w",newline="") as f:
    cols = list(rows[0])
    if variant=="flame":
        cols[cols.index("anonymous")]="tag"
    writer=csv.DictWriter(f,fieldnames=cols,lineterminator="\n")
    writer.writeheader()
    for r in rows:
        record=dict(r,frames=json.dumps(r["frames"],separators=(",",":")))
        if variant=="flame":
            record["tag"]=record.pop("anonymous")
        writer.writerow(record)
# Offline analysis only. Preserve the recorder's raw events and use a single transaction.
with sqlite3.connect(path) as db:
    db.execute("BEGIN")
    # The a field is a source tag. 0 and 1 designate file and anonymous
    # mmap. Native probes 2..4 are decoded by the Observatory reader.
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_map_stacks(
        event_id INTEGER PRIMARY KEY REFERENCES events(id),name TEXT,epoch INTEGER,idx INTEGER,
        bytes INTEGER,anonymous INTEGER,truncated INTEGER,frames TEXT)""")
    db.executemany("INSERT OR REPLACE INTO fleet_map_stacks VALUES (?,?,?,?,?,?,?,?)",
                   ((*list(r.values())[:-1],json.dumps(r["frames"])) for r in rows))

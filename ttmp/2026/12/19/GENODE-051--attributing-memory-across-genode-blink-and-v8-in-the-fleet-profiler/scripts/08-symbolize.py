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
assert variant in ("stack","half")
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

request = re.compile(r"MAPTRACE i=(\d+) n=(\d+) a=([01]) cut=([01])((?: [\da-fA-F]{1,8})*)")
done = re.compile(r"MAPTRACE captured=(\d+) total=(\d+)")
rows = []
complete = {}
with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
    for event, child, epoch, line in db.execute("""
        SELECT e.id,e.component,l.epoch,e.line FROM events e JOIN fleet_launch l
          ON e.component=l.app || '_ui' AND e.us >= l.start_us
         AND (l.retired_us IS NULL OR e.us<l.retired_us)
        WHERE e.line GLOB '*] MAPTRACE *' ORDER BY e.id"""):
        header, _, body = line.partition("] ")
        assert header == "[init -> runtime -> fleet -> " + child
        if m := done.fullmatch(body):
            complete[child,epoch] = tuple(map(int,m.groups()))
        else:
            m = request.fullmatch(body)
            if not m:
                raise ValueError("malformed trace event "+str(event))
            rows.append(dict(event_id=event,name=child,epoch=epoch,idx=int(m[1]),bytes=int(m[2]),
                             anonymous=int(m[3]),truncated=int(m[4]),
                             pcs=[int(x,16) for x in m[5].split()]))

def symbolize(offsets):
    text = subprocess.check_output(["nm","-n",elf],text=True)
    base = int(re.search(r"^([a-f0-9]+) \w _prog_img_beg$",text,re.M)[1],16)
    text = subprocess.check_output(["addr2line","-C","-a","-f","-i","-e",elf],
                                   input="".join(hex(base+n)+"\n" for n in offsets),text=True)
    symbols = {}
    for block in re.split(r"(?m)^0x",text)[1:]:
        addr,*fields = block.splitlines()
        assert len(fields)%2==0
        symbols[int(addr,16)-base] = [s for s in fields[::2] if s != "??"]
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
    print(child,epoch,logged,"maps",sum(r["truncated"] for r in group),"truncated")
    print("largest",max(group,key=lambda r:r["bytes"])["bytes"])
print("\n".join(max(rows,key=lambda r:r["bytes"])["frames"])[:2100])
with (out/("mapping-stacks.csv" if variant=="stack" else "half-mapping-stacks.csv")).open("w",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow(dict(r,frames=json.dumps(r["frames"],separators=(",",":"))))
# Offline analysis only. Preserve the recorder's raw events and use a single transaction.
with sqlite3.connect(path) as db:
    db.execute("BEGIN")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_map_stacks(
        event_id INTEGER PRIMARY KEY REFERENCES events(id),name TEXT,epoch INTEGER,idx INTEGER,
        bytes INTEGER,anonymous INTEGER,truncated INTEGER,frames TEXT)""")
    db.executemany("INSERT OR REPLACE INTO fleet_map_stacks VALUES (?,?,?,?,?,?,?,?)",
                   ((*list(r.values())[:-1],json.dumps(r["frames"])) for r in rows))

#!/usr/bin/env python3
"""From the Genode root, pass the fleet49-shared manifest and wired49 SQLite file."""
from pathlib import Path
import csv
import hashlib
import re
import sqlite3
import subprocess
import sys

dest = Path(__file__).resolve().parents[1] / "sources"
manifest, database = map(Path, sys.argv[1:])
artifacts = {}
for row in manifest.read_text().splitlines():
    digest, path = row.split()
    artifacts[Path(path).name] = (Path(path), digest)

def elf(name):
    path, digest = artifacts[name]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"image input changed: {name}")
    return subprocess.check_output(["readelf", "-lWd", path], text=True)

def write(name, rows):
    with (dest/name).open("w", newline="") as stream:
        w = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

main = elf("blink_window")
libs = re.findall(r"NEEDED.*?\[(.*?)\]", main)
loads = []
for name in ["blink_window"] + sorted(set(libs) - {"ld.lib.so"}):
    for line in (main if name == "blink_window" else elf(name)).splitlines():
        fields = line.split()
        if fields[:1] != ["LOAD"]:
            continue
        assert int(fields[2], 16) % 4096 == 0
        size = int(fields[5], 16)
        loads.append(dict(image=name, flags="".join(fields[6:-1]), file_bytes=int(fields[4],16),
                          mem_bytes=size, rounded_bytes=(size+4095)//4096*4096,
                          sha256=artifacts[name][1]))
rw = sum(l["rounded_bytes"] for l in loads if "W" in l["flags"])
with sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True) as db:
    db.row_factory = sqlite3.Row
    assert db.execute("select ok from finished").fetchone()[0] == 1
    sample = list(db.execute("""select c.*,s.begin_us,s.end_us from fleet_children c
        join fleet_samples s on s.id=c.sample where s.label='full' order by name"""))
    rows = []
    for c in sample:
        if c["binary"] != "blink_window":
            continue
        app = c["name"].removesuffix("_ui")
        lines = db.execute("""select e.us,e.line from events e join fleet_launch l
            on l.app=? and l.epoch=? where e.component=? and e.us between l.start_us and ?
            and (l.retired_us is null or e.us<l.retired_us) order by e.id""",
            (app,c["epoch"],c["name"],c["begin_us"]))
        width = height = frame = None
        for us, line in lines:
            if m := re.search(r"\] blink starting \w+ (\d+)x(\d+)$",line):
                width,height = map(int,m.groups())
            if m := re.search(r"\] PRESENT frame=(\d+) ",line):
                frame = int(m[1])
            if m := re.search(r"\] PA backing_kib=(\d+) ",line):
                assert frame == 1
                rows.append(dict(name=c["name"],epoch=c["epoch"],sample_end_us=c["end_us"],
                                 used_bytes=c["used_bytes"],used_caps=c["used_caps"],width=width,
                                 height=height,raster_payload=width*height*4,elf_rw_model=rw,
                                 first_pa_us=us,first_pa_bytes=int(m[1])*1024))
                break
        else:
            raise ValueError("missing frame evidence for "+app)
assert len(rows)==6 and len(sample)==14
write("elf-loads.csv",loads)
write("window-baseline.csv",rows)
print("Fleet MiB",sum(c["used_bytes"] for c in sample)/2**20)
for field in ("used_bytes","raster_payload","elf_rw_model","first_pa_bytes"):
    print(field, sum(row[field] for row in rows)/2**20)

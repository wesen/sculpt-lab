#!/usr/bin/env python3
"""Emit Tap NDJSON for one completed, symbolized Fleet replay. No console lines or pointers."""
import csv
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(next(here.parents[2].glob("18/GENODE-013--*/scripts/console"))))
from server import read, files

name = sys.argv[1]
source = files()[name]
assert read(source,"summary",{})["status"]=="recorded"
data = read(source,"allocations",{})
events = []

def emit(event_type, **fields):
    events.append({"run":name,"type":event_type,"data":fields})

def mib(n):
    return round(n/2**20, 4)

for i,s in enumerate(data["samples"]):
    view = sum(c["used_bytes"] for c in s["children"] if c["binary"]=="blink_window")
    workers = sum(c["used_bytes"] for c in s["children"] if c["binary"]=="js_service")
    assert view+workers == sum(c["used_bytes"] for c in s["children"])
    emit("fleet.report",label=s["label"],step=i+1,seconds=round(s["end_us"]/1e6,3),
         fleet=mib(view+workers),workers=mib(workers),windows=mib(view),rss=mib(s["host"]["rss"]))

full, = [s for s in data["samples"] if s["label"]=="full"]
for c in full["children"]:
    if c["binary"]!="blink_window":
        continue
    app = c["name"].removesuffix("_ui")
    def same(x):
        return x["epoch"]==c["epoch"] and x["name"]==c["name"] and x["us"]<=full["end_us"]
    def select(kind):
        return [x for x in data["signals"] if x["kind"]==kind and same(x)]
    heap = select("heap")[0]
    assert heap["frame"]==1 and heap["present"]
    window = select("window")[0]
    pa = select("pa")[0]
    emit("window.sample",app=app,epoch=c["epoch"],pd=mib(c["used_bytes"]),caps=c["used_caps"],
         js=mib(heap["used"]),cpp=mib(heap["cpp"]),pa=mib(pa["backing_kib"]*1024),
         raster=mib(window["width"]*window["height"]*4))
    for i,v in enumerate(select("pd")):
        emit("window.phase",app=app,step=i+1,stage=v["phase"],pd=mib(v["pd"]),
             anon=mib(v["anon"]),file=mib(v["file"]),caps=v["caps"])
    frame, = [p for p in select("pd") if p["phase"]=="frame1"]
    calls = [x for x in data["requests"] if same(x)]
    sources = [x for x in select("source") if x["phase"]=="frame1"]
    assert len(calls)==frame["maps"]
    for key,anon in (("anon",1),("file",0)):
        assert sum(c["bytes"] for c in calls if c["anonymous"]==anon)==frame[key]==sum(s[key] for s in sources)
    for row in sources:
        emit("window.caller",app=app,owner=row["owner"],anon=mib(row["anon"]),
             file=mib(row["file"]),largest=mib(row["largest"]))
    for row in calls:
        chain = " → ".join(row["chain"])
        emit("window.request",app=app,site=row["site"],bytes=row["bytes"],mib=mib(row["bytes"]),
             kind="anonymous" if row["anonymous"] else "file",
             path=("… → " if row["truncated"] else "")+chain)
with (here.parent/"sources/local"/(name+"-residency.csv")).open() as f:
    for row in csv.DictReader(f):
        emit("host.mem",elapsed_s=int(row["us"])/1e6,qemu=mib(int(row["Rss"])*1024),
             guest_memfd=mib(int(row["memfd_Rss"])*1024))
for event in events:
    print(json.dumps(event,ensure_ascii=False,separators=(",",":")))

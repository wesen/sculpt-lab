#!/usr/bin/env python3
"""Export the full checkpoint and a folded file, keeping epochs separate."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
out=here.parent/"sources"
sys.path.insert(0,str(next(here.parents[2].glob("18/GENODE-013--*/scripts/console"))))
from allocations import describe_request

run=sys.argv[1]
assert run in ("flame52","deep52")
groups=defaultdict(list)
with (out/(run+"-stacks.csv")).open() as f:
    for line in csv.DictReader(f):
        tag=int(line.pop("tag"))
        rec=describe_request(dict(line,anonymous=tag))
        groups[rec["name"],int(rec["epoch"])].append(rec)
assert len(groups)==7 and sum(name=="tasks_ui" for name,epoch in groups)==2

# Verify against independent counters from the SQLite recorder when collecting.
# The compact CSV, folded stacks and Tap events are reproducible without the DB.
if "--verify-guest" in sys.argv:
    from server import files, read
    data=read(files()[run],"allocations",{})
    full=next(r for r in data["samples"] if r["label"]=="full")
    active={(c["name"],c["epoch"]) for c in full["children"] if c["binary"]=="blink_window"}
    assert active==set(sorted(groups,key=lambda k:k[1])[:-1])
    for key,calls in groups.items():
        signals=[s for s in data["signals"] if (s["name"],s["epoch"])==key]
        mem=next(s for s in signals if s["kind"]=="pd" and s["phase"]=="frame1")
        pool=next(s for s in signals if s["kind"]=="pa")
        window=next(s for s in signals if s["kind"]=="window")
        amounts=Counter()
        for c in calls:
            amounts[c["origin"]]+=int(c["bytes"])
        assert amounts["Anonymous mmap"]==mem["anon"] and amounts["File mmap"]==mem["file"], key
        assert sum(c["origin"].endswith("mmap") for c in calls)==mem["maps"]
        assert amounts["PartitionAlloc"]==pool["backing_kib"]*1024
        assert amounts["Private raster"]==window["width"]*window["height"]*4
    print("All seven launches agree with mmap counters, pool backing and window dimensions.")

folded=Counter()
events=[]
sources=Counter()
def emit(kind,**fields):
    events.append(json.dumps(dict(type="flame."+kind,run=run,data=fields),separators=(",",":")))

viewer={}
for (name,epoch),calls in sorted(groups.items()):
    if name=="tasks_ui" and epoch!=min(e for n,e in groups if n==name):
        continue
    app=name.removesuffix("_ui")
    if "--viewer" in sys.argv:
        viewer[app]=[dict(site=c["site"],origin=c["origin"],bytes=int(c["bytes"]),
                          truncated=int(c["truncated"]),chain=c["chain"]) for c in calls]
        continue
    for c in calls:
        amount=int(c["bytes"])
        lane=c["origin"] if c["origin"].endswith("mmap") else "Native RAM"
        chain=c["chain"]
        frames=[f for f in chain if " @ " in f]
        sources[c["origin"]]+=amount
        leaf=frames[-1] if frames else "No source line"
        location=leaf.partition(" @ ")[2]
        emit("call",app=app,origin=c["origin"],site=c["site"],size=amount,
             cut=int(c["truncated"]),depth=len(chain),located=len(frames),
             leaf=leaf.split(" @ ")[0],file=location.rsplit("/",1)[-1] or "Unavailable")
        path=[app,lane,c["site"],*chain]
        folded[";".join(f.replace(";",",").replace("\n"," ") for f in path)]+=amount
    print(app,epoch,len(calls),"requests",sum(int(c["truncated"]) for c in calls),"depth limited")
if "--viewer" in sys.argv:
    print(json.dumps(viewer,separators=(",",":")))
    sys.exit(0)
assert sum(folded.values())==sum(sources.values())
(out/(run+".ndjson")).write_text("\n".join(events)+"\n")
(out/(run+".folded")).write_text("".join(f"{path} {n}\n" for path,n in sorted(folded.items())))
print(len(events),"requests,",len(folded),"distinct paths")
for key,value in sorted(sources.items()):
    print(key,value,"bytes",round(value/2**20,4),"MiB")

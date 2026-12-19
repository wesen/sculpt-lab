#!/usr/bin/env python3
"""Recompute reported totals offline using just the published exports."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent/"sources"
def rows(run,kind):
    for line in (root/(run+".ndjson")).read_text().splitlines():
        event=json.loads(line)
        assert event["run"]==run
        if event["type"]=="code."+kind:
            yield event["data"]

def indexed(run,kind,key):
    items=list(rows(run,kind))
    result={r[key]:r for r in items}
    assert len(result)==len(items)
    return result

control=indexed("eager52","window","app")
full={}
for run in ("eager52","sparse52","release52","hot52"):
    windows=indexed(run,"window","app")
    assert windows.keys()==control.keys() and len(windows)==6
    checkpoints=indexed(run,"desktop","checkpoint")
    full[run]=c=checkpoints["full"]
    assert sum(w["pd"] for w in windows.values())==c["views"]
    assert c["fleet"]==c["views"]+c["workers"]
    print(run,"views",c["views"],"workers",c["workers"],"full",c["fleet"],
          "held",checkpoints["held"]["fleet"],"repeat",checkpoints["repeat"]["fleet"])
    if run=="release52": continue
    for w in windows.values(): assert w["reserved"]==64*2**20
    if run=="eager52": continue
    calls=list(rows(run,"operation"))
    for app,w in sorted(windows.items()):
        seq=[o for o in calls if o["app"]==app and o["primary"]]
        assert {o["epoch"] for o in seq}=={w["epoch"]}
        assert seq[-1]["backed"]==w["backed"]
        pages=bytearray(64*256)
        for o in seq:
            if o["op"] in ("SetPermissions","Recommit","Decommit"):
                first,n=o["offset"]//4096,o["length"]//4096
                pages[first:first+n]=bytes([("none","R","RW","RWX","RX").index(o["mode"])])*n
            assert len(pages)==64*256
            assert o["accessible"]==4096*(len(pages)-pages.count(0))
            assert o["backed"]==(256<<10)*sum(any(pages[i:i+64]) for i in range(0,len(pages),64))
        tiles=[m for m in rows(run,"map") if m["app"]==app]
        assert len(tiles)==64 and sum(m["kib"] for m in tiles)*1024==w["backed"]
        assert list(pages[:64])==[m["rights"] for m in rows(run,"page") if m["app"]==app]
        for i in range(0,len(pages),64):
            assert not pages[i+2] and not pages[i+63]
        print(" ",app,"KiB peak",max(x["backed"] for x in seq)//1024,"final",w["backed"]//1024)
    print(" total code MiB",sum(w["backed"] for w in windows.values())/2**20)

members=indexed("sparse52","members","phase")
surfaces=indexed("sparse52","surface","app")
for phase,m in members.items(): assert sum(m[k] for k in control)==m["total"]
for key,s in surfaces.items():
    assert s["monitor"]==members["monitor"][key]
    assert s["pixels"]*2**20==s["width"]*s["height"]*4
print("monitor checkpoint",members["monitor"]["total"],"raster MiB",sum(s["pixels"] for s in surfaces.values()))
print("paired reduction MiB",full["eager52"]["fleet"]-full["sparse52"]["fleet"])

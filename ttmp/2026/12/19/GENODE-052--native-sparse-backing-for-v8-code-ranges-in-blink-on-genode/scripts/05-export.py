#!/usr/bin/env python3
"""Export only numeric fields and known labels, with offsets relative to the V8 reservation."""
import json, re, sqlite3, sys
from pathlib import Path
from collections import Counter

here = Path(__file__).resolve().parent
out = here.parent/"sources"
console = next(here.parents[2].glob("18/GENODE-013--*/scripts/console"))
sys.path.insert(0, str(console))
from server import files, read

name = sys.argv[1]
assert name in ("eager52", "sparse52", "hot52", "release52")
native = name in ("sparse52","hot52")
trace = name != "release52"
path = files()[name]
assert read(path,"summary",{})["status"] == "recorded"
db = sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
db.row_factory = sqlite3.Row
desktop = read(path,"allocations",{})["samples"]
events = []
page, unit, total = 4096, 256<<10, 64<<20
modes = ("none","R","RW","RWX","RX","JIT reserve")
names = {"desktop_notes","files","monitor","notebook","relay","tasks"}
def event(kind,**data):
    events.append(dict(type="code."+kind,run=name,data=data))

def lifetime(app, epoch, start, end, full):
    # Only read this process's own records. Desktop and native self-test are separate.
    component = app+"_ui" if app!="atlas" else "shell"
    rows = db.execute("""SELECT us,line FROM events WHERE component=? AND us BETWEEN ? AND ?
                         AND line LIKE '%CODE_%' ORDER BY id""",(component,start,end))
    sequence = 0
    rights = bytearray(total//page)
    samples = []
    requests = []
    testing = False
    checks = scripts = 0
    for us,line in rows:
        if "CODE_TEST begin" in line:
            testing = True
        if "CODE_TEST pass" in line:
            assert testing and last_test == (0,0,0)
            testing = False
            checks += 1
        if "CODE_JS pass" in line:
            scripts += 1
        match = re.search(r'CODE_RAM reserved=(\d+) mapped=(\d+) backed=(\d+)',line)
        if match:
            counters = tuple(map(int,match.groups()))
            if testing:
                last_test = counters
                continue
            samples.append(counters)
        match = re.search(r'CODE_REQ i=(\d+) op=(\w+) off=(\d+) len=(\d+) arg=(\d+)',line)
        if not match: continue
        idx,op,off,size,arg = match.groups()
        idx,off,size,arg = map(int,(idx,off,size,arg))
        assert idx==sequence+1 and off%page==size%page==0 and off+size<=total
        sequence = idx
        mode = "-"
        if op=="reserve":
            assert (idx,off,size,arg)==(1,0,total,5)
            mode = modes[arg]
        elif op=="align":
            assert idx==2 and arg==unit
            continue
        elif op in ("SetPermissions","Recommit","Decommit"):
            mode = modes[arg]
            rights[off//page:(off+size)//page] = bytes([arg])*(size//page)
        elif op != "DiscardSystem":
            raise ValueError("Unexpected operation in the recorded interval: "+op)
        mapped = len(rights)-rights.count(0)
        live = sum(any(rights[i:i+unit//page]) for i in range(0,len(rights),unit//page))
        requests.append(dict(app=app,epoch=epoch,step=idx,us=us,op=op,offset=off,length=size,
                             mode=mode,accessible=mapped*page,expected=live*unit,primary=full))
    assert not testing and sequence>=2, (app,epoch,sequence)
    if name=="hot52":
        assert checks==scripts==1,(app,checks,scripts)
    if native:
        assert len(requests)==len(samples),(app,len(requests),len(samples))
    else:
        assert not samples
    for i,req in enumerate(requests):
        expected = req.pop("expected")
        if native:
            reserve,accessible,backed = samples[i]
            assert (reserve,accessible,backed)==(total,req["accessible"],expected),(app,i,samples[i],req)
            req.update(backed=backed)
        event("operation",**req)
    return rights,requests

def mib(b): return b/2**20
full, = [s for s in desktop if s["label"]=="full"]
repeat, = [s for s in desktop if s["label"]=="repeat"]
assert {c["name"][:-3] for c in full["children"] if c["binary"]=="blink_window"}==names
def child(sample,app):
    c, = [c for c in sample["children"] if c["name"]==app+"_ui"]
    return c
assert child(full,"tasks")["epoch"]!=child(repeat,"tasks")["epoch"]
for s in desktop:
    view = sum(c["used_bytes"] for c in s["children"] if c["binary"]=="blink_window")
    workers = sum(c["used_bytes"] for c in s["children"] if c["binary"]=="js_service")
    assert view+workers==sum(c["used_bytes"] for c in s["children"])
    if s["label"]=="held":
        assert all(not c["name"].startswith("tasks") for c in s["children"])
    event("desktop",checkpoint=s["label"],step=s["id"],views=mib(view),workers=mib(workers),
          fleet=mib(view+workers),host=mib(s["host"]["rss"]))
    if name=="sparse52":
        by_app = {c["name"][:-3]:mib(c["used_bytes"]) for c in s["children"] if c["binary"]=="blink_window"}
        assert set(by_app)<=names and sum(by_app.values())==mib(view)
        event("members",step=s["id"],phase=s["label"],total=mib(view),
              **{app:by_app.get(app,0) for app in sorted(names)})
    if s["label"] in ("full","held","repeat"):
        print(name,s["label"],"views, workers, total",mib(view),mib(workers),mib(view+workers))

for app in sorted(names):
    c = child(full,app)
    values = dict(app=app,epoch=c["epoch"],pd=mib(c["used_bytes"]),caps=c["used_caps"])
    if trace:
        start, = db.execute("SELECT start_us FROM fleet_launch WHERE app=? AND epoch=?",(app,c["epoch"])).fetchone()
        rights,requests = lifetime(app,c["epoch"],start,full["end_us"],True)
        values.update(reserved=total,accessible=requests[-1]["accessible"],rwx=rights.count(3)*page)
        if native:
            values["backed"] = requests[-1]["backed"]
            values["unused"] = total-values["backed"]
            for index in range(64):
                first = index*(1<<20)//page
                parts = rights[first:first+(1<<20)//page]
                count = sum(any(parts[i:i+unit//page]) for i in range(0,len(parts),unit//page))
                event("map",app=app,mib=index,kib=count*unit//1024)
            # One heat cell per hardware page in the first V8 unit.
            for index,mode in enumerate(rights[:unit//page]):
                event("page",app=app,index=index,rights=mode)
        print(app, values)
    if name == "sparse52":
        monitor, = [s for s in desktop if s["label"]=="monitor"]
        at_monitor = child(monitor,app)
        assert at_monitor["epoch"] == c["epoch"]
        lines = db.execute("""SELECT line FROM events WHERE component=? AND us BETWEEN ? AND ?
                              AND (line LIKE '%blink starting %' OR line LIKE '%PA backing_kib=%')
                              ORDER BY id""",(app+"_ui",start,monitor["end_us"])).fetchall()
        dims = re.search(r'blink starting \w+ (\d+)x(\d+)',lines[0][0])
        pool = re.search(r'PA backing_kib=(\d+)',lines[1][0])
        width,height = map(int,dims.groups())
        raster = width*height*4
        event("surface",app=app,width=width,height=height,monitor=mib(at_monitor["used_bytes"]),
              pixels=mib(raster),pool=int(pool[1])/1024,percent=100*raster/at_monitor["used_bytes"])
    event("window",**values)
if trace:
    # Keep the replacement view and the shell out of simultaneous six-window totals.
    c = child(repeat,"tasks")
    start, = db.execute("SELECT start_us FROM fleet_launch WHERE app='tasks' AND epoch=?",(c["epoch"],)).fetchone()
    lifetime("tasks",c["epoch"],start,repeat["end_us"],False)
    lifetime("atlas",0,0,full["end_us"],False)
print(name,Counter(e["type"] for e in events))
(out/(name+".ndjson")).write_text("".join(json.dumps(e,separators=(',',':'))+"\n" for e in events))

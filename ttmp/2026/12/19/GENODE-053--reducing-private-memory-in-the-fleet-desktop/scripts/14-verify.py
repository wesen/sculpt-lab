#!/usr/bin/env python3
"""Run without QEMU using only the exported aggregate observations."""
import csv, json
from collections import Counter
from pathlib import Path

root=Path(__file__).resolve().parents[1]/"sources"
def load(name):
    return [json.loads(line) for line in (root/(name+".ndjson")).read_text().splitlines()]
for run in ("owner53","trim53","meter53","buffer53","low53","direct53","final53"):
    rows=load(run)
    counts=Counter()
    apps=set()
    for row in rows:
        assert row["run"]==run
        data=row["data"]
        if row["type"]=="footprint.child":
            assert data["child"] not in apps
            apps.add(data["child"])
            counts[data["binary"]]+=data["pd"]
    for row,checkpoint in zip([r for r in rows if r["type"]=="footprint.desktop"],("full","held","repeat"),strict=True):
        d=row["data"]
        assert d["checkpoint"]==checkpoint and d["fleet"]==d["workers"]+d["views"]
        if checkpoint=="full":
            assert len(apps)==14
            assert counts["blink_window"]==d["views"] and counts["js_service"]==d["workers"]
    print(run,"checkpoints and totals agree")

with (root/"meter53-grants.csv").open() as f:
    grants=list(csv.DictReader(f))
keys={(r['child'],r['epoch'],r['object']) for r in grants}
assert len(keys)==len(grants)
for r in grants:
    assert int(r["bytes"])>0
    if r["end_event"]:
        assert int(r["end_event"])>int(r["start_event"])
        assert int(r["end_us"])>=int(r["start_us"])
    if r["epoch"]=="4":
        assert r["end_event"]
for child in ["tasks","tasks_ui"]:
    first=[r for r in grants if r["epoch"]=="4" and r["child"]==child]
    second=[r for r in grants if r["epoch"]=="9" and r["child"]==child]
    assert max(int(r["end_us"]) for r in first)<min(int(r["start_us"]) for r in second)
    print(child,len(first),"returned before new instance")

rows=load("meter53-ownership")
for r in rows:
    if r["type"]=="footprint.owner":
        d=r["data"]
        assert d["live"]+d["gap"]==d["pd"]
        if d["checkpoint"]=="held":
            assert d["child"] not in ("tasks","tasks_ui")
ctl={r["data"]["phase"]:r["data"] for r in load("trim53-ownership") if r["type"]=="footprint.allocator"}
assert ctl["unmap"]["pd"]==ctl["unmap2"]["pd"]
assert ctl["free"]["allocated"]==ctl["unmap2"]["allocated"]
assert ctl["malloc"]["allocated"]-ctl["free"]["allocated"]==256*1024
print(len(keys),"unique grants and allocator controls verified")

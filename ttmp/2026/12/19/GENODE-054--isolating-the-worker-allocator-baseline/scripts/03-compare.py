#!/usr/bin/env python3
"""Pair identical workers, preserving separate PD, caps and V8 counters."""
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
previous=next(root.parent.glob("GENODE-053--*"))
out=root/"sources"

def rows(run,kind):
    folder=previous/"sources" if run.endswith("53") else out
    records=[json.loads(line) for line in (folder/(run+".ndjson")).read_text().splitlines()]
    assert all(row["run"]==run for row in records)
    return [row["data"] for row in records if row["type"]=="footprint."+kind]

def workers(run):
    totals=rows(run,"desktop")
    assert [row['checkpoint'] for row in totals]==['full','held','repeat']
    children=rows(run,"child")
    group={row["child"]:row for row in children if row["binary"]=="js_service"}
    assert len(children)==14 and len(group)==8
    assert sum(row["pd"] for row in group.values())==totals[0]["workers"]
    return group

def startup(run):
    phases=rows(run,"phase")
    groups={(r["app"],r["phase"]):r for r in phases}
    assert len(groups)==len(phases)==80
    return groups

ctrl=workers("ctrl54")
trial=workers("slab54")
before=startup("share53")
after=startup("stage54")
assert before.keys()==after.keys() and ctrl.keys()==trial.keys()
result=[]
for app in sorted(ctrl):
    a,b=ctrl[app],trial[app]
    p,q=before[app,"program"],after[app,"program"]
    data=dict(app=app,control=a["pd"],slab=b["pd"],saved=a["pd"]-b["pd"],
              control_caps=a["caps"],slab_caps=b["caps"],
              old_entry=before[app,"entry"]["pd"],new_entry=after[app,"entry"]["pd"],
              old_used=p["used"],new_used=q["used"])
    result.append(dict(type="footprint.allocator_pair",run="pair54",data=data))
    print(app,data["saved"],data["old_entry"],data["new_entry"],p["used"],q["used"])
print("saved bytes",sum(r["data"]["saved"] for r in result))
(out/"pair54.ndjson").write_text("".join(json.dumps(r,separators=(",",":"))+"\n" for r in result))

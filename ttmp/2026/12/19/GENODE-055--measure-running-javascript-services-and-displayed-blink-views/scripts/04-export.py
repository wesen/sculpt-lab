#!/usr/bin/env python3
"""Extract live JS heaps by process lifetime, with an independent first refresh."""
import csv, json, sqlite3, sys
from pathlib import Path

out=Path(__file__).resolve().parents[1]/"sources"
recorder=next(out.parents[2].glob("17/GENODE-010--*/scripts/10-serial"))
sys.path.insert(0,str(recorder))
from fleet_db import HEAP_SCHEMA, observe_heap

def collect(run):
    records=[]
    def emit(kind, **data):
        records.append(dict(type="heap."+kind, run=run, data=data))
    path=recorder.parents[1]/"sources/local/serial"/(run+".db")
    with sqlite3.connect(path.as_uri()+"?mode=rw", uri=True) as db:
        db.row_factory=sqlite3.Row
        db.executescript(HEAP_SCHEMA)
        # Also index captures made before the live parser was installed.
        for row in db.execute("SELECT id,us,line FROM events WHERE line LIKE '%] JSHEAP %'"):
            observe_heap(db,*row)
        counts=db.execute("SELECT count(*) FROM fleet_heap").fetchone()[0]
        assert counts==db.execute("SELECT count(*) FROM events WHERE line LIKE '%] JSHEAP %'").fetchone()[0]
        samples=[dict(r) for r in db.execute("SELECT * FROM fleet_heap_ready ORDER BY event_id")]
        assert samples and all(0<r["used"]<=r["total"] and r["contexts"]>0 for r in samples)
        with (out/(run+"-samples.csv")).open("w", newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(samples[0]),lineterminator="\n")
            w.writeheader()
            w.writerows(samples)
        views=list(db.execute("""SELECT h.*,l.app,l.epoch FROM fleet_heap h JOIN fleet_launch l
            ON h.child=l.app||'_ui' AND h.us>=l.start_us+l.frame_us
            AND (l.retired_us IS NULL OR h.us<l.retired_us)
            WHERE phase='presented' ORDER BY event_id"""))
        for v in views:
            emit("first",**dict(v))
        for label,action in (("full","idle_monitor"),("held","idle_stopped"),("repeat","idle_repeat")):
            start,stop,idx=db.execute("""SELECT a.begin_us,s.begin_us,s.id FROM fleet_actions a, fleet_samples s
                WHERE s.label=? AND a.label=?""",(label,action)).fetchone()
            children=list(db.execute("SELECT * FROM fleet_children WHERE sample=?",(idx,)))
            assert len(children)==(12 if label=="held" else 14)
            totals=[]
            for child in children:
                group=[r for r in samples if r["child"]==child["name"] and r["epoch"]==child["epoch"]
                       and start<=r["us"]<=stop]
                if not group:
                    raise ValueError(f"No ready heap for {child['name']} in {label} idle interval")
                last=group[-1]
                assert (last["phase"]=="window")== (child["binary"]=="blink_window")
                totals.append(last)
                emit("live",checkpoint=label,age_us=stop-last["us"],observations=len(group),
                     min_used=min(r["used"] for r in group),max_used=max(r["used"] for r in group),
                     parent=child["used_bytes"], **last)
            for phase in ("worker","window"):
                subset=[r for r in totals if r["phase"]==phase]
                sums={k:sum(r[k] for r in subset) for k in ("used","total","physical","external","native","executable","pd")}
                print(run,label,phase,len(subset),*(round(n/2**20,3) for n in sums.values()))
                emit("sum",checkpoint=label,phase=phase,children=len(subset),**sums)
        assert len(views)==7 and len(set((r["app"],r["epoch"]) for r in views))==len(views)
    (out/(run+".ndjson")).write_text("".join(json.dumps(r,separators=(",",":"))+"\n" for r in records))

for run in sys.argv[1:]:
    assert run.isalnum()
    collect(run)

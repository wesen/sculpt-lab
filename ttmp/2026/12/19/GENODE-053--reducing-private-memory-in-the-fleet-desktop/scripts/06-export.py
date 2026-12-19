#!/usr/bin/env python3
"""Index worker startup by lifetime and export checkpoint charges to Tap."""
from pathlib import Path
import argparse,json,re,sqlite3
out=Path(__file__).resolve().parents[1]/"sources"
serial=next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))
pattern=re.compile(r"WORKMEM phase=(\w+) pd=(\d+) caps=(\d+) used=(\d+) total=(\d+) physical=(\d+) external=(\d+)$")
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out",type=Path,default=out)
parser.add_argument("runs",nargs="+")
args=parser.parse_args()
out=args.out
for run in args.runs:
    assert run.isalnum()
    rows=[]
    def emit(kind,**data):
        rows.append(dict(type="footprint."+kind,run=run,data=data))
    with sqlite3.connect((serial/(run+".db")).as_uri()+"?mode=rw",uri=True) as db:
        db.row_factory=sqlite3.Row
        db.execute("BEGIN")
        db.execute("""CREATE TABLE IF NOT EXISTS worker_phase(
          event_id INTEGER PRIMARY KEY REFERENCES events(id), app TEXT, epoch INTEGER, phase TEXT,
          pd INTEGER,caps INTEGER,used INTEGER,total INTEGER,physical INTEGER,external INTEGER)""")
        for r in db.execute("""select e.id,e.component,l.epoch,e.line from events e join fleet_launch l
         on e.component=l.app and e.us>=l.start_us and (l.retired_us is null or e.us<l.retired_us)
         where e.line like '%] WORKMEM %' order by e.id"""):
            body=r["line"].removeprefix("[init -> runtime -> fleet -> "+r["component"]+"] ")
            m=pattern.fullmatch(body)
            assert m,body
            db.execute("INSERT OR REPLACE INTO worker_phase VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (*r[:3],m[1],*map(int,m.groups()[1:])))
        for snap in db.execute("select * from fleet_samples order by id"):
            label=snap["label"]
            if label not in ("full","held","repeat"):continue
            c=list(db.execute("select * from fleet_children where sample=?",(snap["id"],)))
            assert len(c)==(12 if label=="held" else 14)
            windows=sum(r["used_bytes"] for r in c if r["binary"]=="blink_window")
            charge=sum(r["used_bytes"] for r in c)
            print(run,label,charge/2**20,windows/2**20,(charge-windows)/2**20)
            emit("desktop",checkpoint=label,views=windows,workers=charge-windows,fleet=charge,
                 caps=sum(r["used_caps"] for r in c))
            if label!="full":continue
            for r in c:
                emit("child",child=r["name"],binary=r["binary"],pd=r["used_bytes"],caps=r["used_caps"])
                prev=0
                for i,s in enumerate(db.execute("select * from worker_phase where app=? and epoch=? order by event_id",(r["name"],r["epoch"]))):
                    emit("phase",step=i,delta=s["pd"]-prev,**dict(s))
                    prev=s["pd"]
        assert any(e['type']=='footprint.desktop' and e['data']['checkpoint']=='full' for e in rows)
        if run in ('probe53','share53','stage54'):
            assert sum(e['type']=='footprint.phase' for e in rows)==80
    (out/(run+".ndjson")).write_text("".join(json.dumps(e,separators=(",",":"))+"\n" for e in rows))

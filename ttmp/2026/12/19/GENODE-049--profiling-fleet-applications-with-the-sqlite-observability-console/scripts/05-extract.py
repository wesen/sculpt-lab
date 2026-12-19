#!/usr/bin/env python3
"""Extract the reviewed measurements from closed, local SQLite recordings."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import csv, hashlib, json, re, sqlite3, sys

out=Path(__file__).resolve().parents[1]/"sources"
serial=next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))
tables=defaultdict(list)
def add(table, **kw):
    tables[table].append(dict(run=name,**kw))
def collect(c):
    c.row_factory=sqlite3.Row
    def value(sql,*args):
        return c.execute(sql,args).fetchone()[0]
    assert value("pragma quick_check")=="ok" and value("select ok from finished")==1
    assert value("select count(*) from fleet_latest")==14
    assert value("select count(*) from fleet_launch")==9
    assert value("select count(*) from fleet_launch where app='tasks' and retired_us is not null")==1
    assert value("select count(*) from fleet_actions where lower_us is not null")==2
    assert value("select count(*) from kvm") and value("select count(*) from pressure")
    assert not value("select count(*) from events where line like '%Sampler ended%'")
    s=json.loads(value("select settings from run"))
    assert s["fleet"] and s["cpus"]==2 and s["ram"]==12288 and s["memfd"]
    # Hash the backing image. A run name alone does not identify a build.
    with open(s["image"],"rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    at=lambda k:value("select min(us) from fleet_events where kind=?",k)
    q="""select round(100.*(max(cpu_us)-min(cpu_us))/(max(us)-min(us)),3),
           max(backup_us)-min(backup_us) from pressure"""
    pressure,backup=c.execute(q).fetchone()
    read=value("select max(bytes) from block_reads")
    add("runs",image_sha256=digest,init_us=value("select min(us) from events where mark='init'"),
        fleet_us=at("fleet_ready"),atlas_us=at("atlas_frame"),largest_drive_read_bytes=read,
        host_cpu_pressure_pct=pressure,backup_cpu_us=backup,
        sampled_swapout_pages=value("select max(pswpout)-min(pswpout) from host"))
    for row in c.execute("select * from fleet_launch order by epoch"):
        add("launch",**dict(row))
    for row in c.execute("select label,begin_us,end_us,lower_us from fleet_actions order by begin_us"):
        if row["lower_us"]!=None:
            add("input",label=row[0],start_us=row[1],lower_us=row[3]-row[1],upper_us=row[2]-row[1])
        if not row[0].startswith("idle_"):continue
        h=list(c.execute("select * from host where us between ? and ? order by us",tuple(row)[1:3]))
        first,last=h[0],h[-1]
        dt=(last["us"]-first["us"])/1e6
        cpu=sum(last[k]-first[k] for k in ("user_s","system_s","guest_s"))/dt
        add("idle",phase=row[0],samples=len(h),span_s=dt,busy_cores=round(cpu,4),
            guest_cores=round((last["guest_s"]-first["guest_s"])/dt,4),
            scheduler_wait_s=round(last["runqueue_s"]-first["runqueue_s"],4),
            mean_rss_mib=round(sum(x["rss"] for x in h)/len(h)/1048576,2))
    for r in c.execute("""select s.label,s.begin_us,s.end_us,c.name,c.binary,c.epoch,c.child_id,c.used_bytes,c.used_caps
            from fleet_samples s join fleet_children c on s.id=c.sample order by s.id,c.name"""):
        add("children",**dict(r))
    for r in c.execute("""select e.us,r.* from fleet_rom r join events e on e.id=r.event_id
        where path glob '*/local/blink_window' or path glob '*/local/desktop_shell'
        or path glob '*/local/js_service' order by e.id"""):
        add("backing",**dict(r))
    for r in c.execute("""select us,line from events where line like '%PERF fill=%'"""):
        m=re.search(r' name=(\S+)',r[1])
        if m and m[1].split('/')[-1] in ('js_service','blink_window','desktop_shell'):
            add("fill",us=r[0],path=m[1],**dict(re.findall(r'(\w+)=(\d+)',r[1])))
    print(name,at("atlas_frame"),read,pressure)
def export():
    for key,rows in tables.items():
        with (out/(key+".csv")).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

for name in sys.argv[1:] or ["desk49","cache49","before49","shared49","again49","repeat49"]:
    path=serial/(name+".db")
    if not path.is_file() or (Path(str(path)+"-wal").exists() and Path(str(path)+"-wal").stat().st_size):
        raise RuntimeError("expected a closed and checkpointed recording: "+name)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as c:
        collect(c)
export()

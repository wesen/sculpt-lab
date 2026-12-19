#!/usr/bin/env python3
"""Reconstruct private grant lifetimes, provider objects and allocator controls."""
import collections, csv, json, re, sqlite3, sys
from pathlib import Path

out = Path(__file__).resolve().parents[1] / "sources"
serial = next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))


def ledger(db):
    launches = collections.defaultdict(collections.deque)
    for app, epoch in db.execute("SELECT app,epoch FROM fleet_launch ORDER BY start_us"):
        for name in (app, app+"_ui"):
            launches[name].append(epoch)
    active = {}
    intervals = []
    for event, us, line in db.execute("SELECT id,us,line FROM events WHERE line LIKE 'GRANT %' ORDER BY id"):
        _, name, seq, op, size, oid = line.split()
        seq, size, oid = map(int, (seq, size, oid))
        if op == 'open':
            assert name not in active and seq == 1
            epoch = launches[name].popleft() if name != 'depot_rom' else 0
            active[name] = [epoch, 1, {}]
            continue
        epoch, last, live = active[name]
        assert last+1 == seq, (name, epoch, last, seq)
        active[name][1] = seq
        if op == 'close':
            assert not live
            del active[name]
        elif op == 'alloc':
            assert seq == oid and size > 0
            live[oid] = [name, epoch, oid, size, event, us, None, None]
            intervals.append(live[oid])
        else:
            assert op == 'free'
            item = live.pop(oid)
            assert item[3] == size
            item[6:] = [event, us]
    assert intervals
    db.execute("""CREATE TABLE IF NOT EXISTS ram_grant(
        child TEXT,epoch INTEGER,object INTEGER,bytes INTEGER,start_event INTEGER REFERENCES events(id),
        start_us INTEGER,end_event INTEGER REFERENCES events(id),end_us INTEGER,
        PRIMARY KEY(child,epoch,object))""")
    db.execute("DELETE FROM ram_grant")
    db.executemany("INSERT INTO ram_grant VALUES (?,?,?,?,?,?,?,?)", intervals)
    return intervals


def record(run):
    rows = []
    def emit(kind, **data):
        rows.append(dict(type='footprint.'+kind,run=run,data=data))
    with sqlite3.connect((serial/(run+".db")).as_uri()+"?mode=rw", uri=True) as db:
        db.execute('BEGIN')
        grants = ledger(db)
        if run=="meter53":
            with (out/"meter53-grants.csv").open("w",newline="") as f:
                writer = csv.writer(f,lineterminator="\n")
                writer.writerow(["child","epoch","object","bytes","start_event","start_us","end_event","end_us"])
                writer.writerows(grants)
            for sample, label, begin, end in db.execute("SELECT * FROM fleet_samples ORDER BY id"):
                for name, epoch in db.execute("SELECT name,epoch FROM fleet_children WHERE sample=?", (sample,)):
                    live = [g for g in grants if g[:2]==[name,epoch] and g[5]<=begin and (g[7] is None or g[7]>begin)]
                    emit("interval",lifetime=f"{name} · {epoch}",stage=f"{sample:02d} {label}",
                         charge=sum(g[3] for g in live),objects=len(live))
        for sample, label, begin, end in db.execute("SELECT * FROM fleet_samples WHERE label IN ('full','held','repeat')"):
            total = counted = 0
            for name, epoch, pd in db.execute("SELECT name,epoch,used_bytes FROM fleet_children WHERE sample=?", (sample,)):
                group = [g for g in grants if g[:2] == [name,epoch]]
                assert group, (name,epoch)
                live = [g for g in group if g[5]<=begin and (g[7] is None or g[7]>begin)]
                unstable = sum(1 for g in group for t in (g[5],g[7]) if t and begin<t<=end)
                charge = sum(g[3] for g in live)
                # The PD report is asynchronous. Preserve the signed difference.
                if charge > pd: print("unreconciled", label, name, pd-charge)
                total += pd
                counted += charge
                emit("owner",child=name,epoch=epoch,checkpoint=label,pd=pd,live=charge,
                     objects=len(live),gap=pd-charge,changes=unstable)
            print(run,label,"PD, objects, difference MiB",*(x/2**20 for x in (total,counted,total-counted)))
            if label=="full":
                for server,obj,size,refs,path in db.execute("""SELECT server,object,fleet_rom.bytes,max(refs),path
                    FROM fleet_rom JOIN events ON events.id=event_id
                    WHERE us<=? AND (path LIKE '%.ttf' OR path LIKE '%icudtl.dat' OR
                    path LIKE '%/blink_window' OR path LIKE '%/js_service') GROUP BY server,object,fleet_rom.bytes,path""",(begin,)):
                    emit("rom",provider=server,object=obj,volume=size,peak=refs,path=path)
        for name,line in db.execute("SELECT component,line FROM events WHERE line LIKE '%] CAPACITY phase=%' ORDER BY id"):
            if name!='vault': continue
            data = dict(re.findall(r'(\w+)=(\w+)',line))
            phase = data.pop("phase")
            assert data["ctl"]=='1'
            emit("allocator",child=name,step=sum(e["type"]=="footprint.allocator" for e in rows),
                 phase=phase,**{k:int(v) for k,v in data.items()})
    assert any(e['type']=='footprint.rom' for e in rows)
    (out/(run+"-ownership.ndjson")).write_text("".join(json.dumps(e,separators=(",",":"))+"\n" for e in rows))


if __name__=="__main__":
    for name in sys.argv[1:]:
        assert name.isalnum()
        record(name)

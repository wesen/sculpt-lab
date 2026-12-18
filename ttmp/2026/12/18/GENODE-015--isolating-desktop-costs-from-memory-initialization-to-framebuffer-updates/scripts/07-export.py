"""Export GENODE-010 recorder samples for the memory, ROM and V8 experiments."""
import csv
from pathlib import Path
import re
import sqlite3
import sys

ticket = Path(__file__).resolve().parents[1]
data = next(ticket.parents[1].glob("17/GENODE-010--*/sources/local/serial"))

def values(line):
    return {k:int(v) for k,v in re.findall(r"([a-z_]+)=(\d+)\b",line)}

def event(text):
    return next((us,line) for us,line in events if text in line)

def bounded(table, fields, begin, end, condition="1"):
    def row(op, order, stamp):
        # SQL identifiers are constants in this script.
        return db.execute(f"SELECT us,{fields} FROM {table} WHERE {condition} "
                          f"AND us {op} ? ORDER BY us {order} LIMIT 1", (stamp,)).fetchone()
    left, right = row("<=", "DESC", begin), row(">=", "ASC", end)
    if not left or not right:
        return {}
    out = {table+"_from":left[0],table+"_to":right[0]}
    for col,a,b in zip(fields.split(','),left[1:],right[1:]):
        out[table+"_"+col] = b-a if a is not None and b is not None else None
    return out

def memory():
    init, text = event("assigned to init")
    row = dict(run=name, init_us=init, init_mib=int(text.split()[0]))
    row["peak_rss_mib"] = round(db.execute("SELECT max(rss) FROM host").fetchone()[0]/2**20,2)
    if name.endswith(("-hw1", "-hwpre1")):
        return [row]
    begin = event("phase=begin bits=12")[0]
    end, line = event("phase=end bits=12")
    row.update(start_us=begin, end_us=end, span_us=end-begin, **values(line))
    ranges = set()
    for us,line in events:
        if not begin <= us <= end or "limited untyped" not in line or "device memory" in line:
            continue
        lo,hi = re.search(r"\[([0-9a-f]+),([0-9a-f]+)\)",line).groups()
        ranges.add((int(lo,16),int(hi,16)))
    row["excluded_bytes"] = sum(hi-lo for lo,hi in ranges)
    counters = [values(line) for _,line in events if 'kernel=retype' in line]
    if counters:
        row.update({k:sum(c[k] for c in counters) for k in counters[0] if k!='cpu'})
        assert row["device_objects"] == row["devices"]
        assert row["pages"] == row["ram_objects"] + row["devices"]
        for col in ["reset_ticks","create"]:
            row[col+"_pct"] = round(100*row[col]/row["total"],3)
    # The recorder can exit immediately after init. Use inner samples for this short tail.
    lo,hi=db.execute("SELECT min(us),max(us) FROM host WHERE us BETWEEN ? AND ?",(begin,end)).fetchone()
    if lo is not None and hi>lo:
        row.update(bounded("host","rss,minflt,majflt,runqueue_s,system_s",lo,hi))
        row.update(bounded("pressure","cpu_us,io_us,backup_us",lo,hi))
    for i,(cpu,) in enumerate(db.execute("SELECT DISTINCT cpu FROM kvm ORDER BY cpu")):
        lo,hi=db.execute("SELECT min(us),max(us) FROM kvm WHERE cpu=? AND us BETWEEN ? AND ?",(cpu,begin,end)).fetchone()
        if lo is not None and hi>lo:
            row.update({f"vcpu{i}_"+k:v for k,v in bounded("kvm","pf_taken,pf_fixed,exits",lo,hi,"cpu='"+cpu+"'").items()})
    return [row]

def rom():
    path = "/lab/bin/x86_64/web_browser/local/web_browser"
    reserve = values(event("PERF reserve="+path)[1])
    end, line = event("name="+path)
    fill = values(line)
    begin, line = event(f"PERF rom=begin transfer={fill['fill']} ")
    resp = values(event(f"PERF rom=end transfer={fill['fill']} ")[1])
    assert resp["copied"] == reserve["bytes"] == values(line)["bytes"]
    out = dict(run=name,start_us=begin,end_us=end,reserve_ticks=reserve["ticks"],
               capacity=values(line)["capacity"],**resp, **fill)
    out["ack_pct"]=round(100*fill["ack"]/fill["total"],2)
    out["copy_pct"]=round(100*fill["copy"]/fill["total"],2)
    out["js_sealed"]=sum('PERF sealed=/lab/bin/x86_64/js_service/' in text for _,text in events)
    out["js_fills"]=sum('name=/lab/bin/x86_64/js_service/' in text for _,text in events)
    out.update(bounded("block_reads","bytes,ops,ns",begin,end,"device='ide0-hd0'"))
    out.update(bounded("host","read_bytes,runqueue_s,minflt",begin,end))
    out.update(bounded("pressure","cpu_us,io_us,backup_us",begin,end))
    out["browser_start_us"]=event("web_browser started")[0]
    out["frame_us"]=event("web_browser content frame")[0]
    return [out]

def startup():
    out=[]
    for us,line in events:
        if 'PERF v8=' not in line: continue
        kind = line.split('PERF v8=')[1].split()[0]
        sample = values(line)
        if 'run' in sample:
            sample['script_run'] = sample.pop('run')
        out.append(dict(run=name,us=us,kind=kind,**sample))
    assert [e["kind"] for e in out] == ['platform','builtin','snapshot','restored','restored','builtin']
    return out

mode, *names=sys.argv[1:]
rows=[]
for name in names:
    db=sqlite3.connect((data/(name+'.db')).as_uri()+'?mode=ro',uri=True)
    assert db.execute("SELECT ok FROM finished").fetchone()==(1,),name
    events=db.execute('SELECT us,line FROM events ORDER BY id').fetchall()
    rows.extend({'run':name,'tsc_khz':next((int(m[1]) for _,l in events if (m:=re.search(r'TSC (\d+) kHz',l))),None),**r}
                for r in {'memory':memory,'rom':rom,'startup':startup}[mode]())
    db.close()
out=csv.DictWriter(sys.stdout,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
out.writeheader()
out.writerows(rows)

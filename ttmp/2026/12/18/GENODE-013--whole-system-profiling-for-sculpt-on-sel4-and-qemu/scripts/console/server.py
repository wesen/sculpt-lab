"""Local-only read API for the Sculpt recorder. No SQL or paths from the browser."""
import argparse
from allocations import read_allocations
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

UI = Path(__file__).resolve().parent
DATA = next(UI.parents[3].glob("17/GENODE-010--*/sources/local/serial"))
NAMES = re.compile(r"[a-zA-Z0-9_-]+")
FILES = {"/":("index.html","text/html"),"/main.js":("dist/main.js","text/javascript"),
         "/main.css":("dist/main.css","text/css")}

def files():
    return {p.stem:p for p in DATA.glob("*.db") if not p.is_symlink() and NAMES.fullmatch(p.stem)}

def rows(db, sql, args=()):
    return [dict(row) for row in db.execute(sql,args)]

def read(path, mode, query):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.execute("pragma query_only=on")
        db.execute("begin")
        tables={r[0] for r in db.execute("select name from sqlite_master")}
        if "events" not in tables:
            return None
        if mode=="allocations":
            return read_allocations(db, tables)
        if mode=="events":
            filters=["id < ?"]
            args=[int(query.get("before",2**63-1))]
            if query.get("q"):
                filters.append("instr(lower(line),lower(?))>0")
                args.append(query["q"])
            if query.get("pd"):
                filters.append("component=?")
                args.append(query["pd"])
            if query.get("at"):
                filters.append("us<=?")
                args.append(round(float(query["at"])*1e6))
            return rows(db,"select id,us,component,line from events where "+" and ".join(filters)+
                        " order by id desc limit 100",args)
        info=json.loads(db.execute("select settings from run").fetchone()[0]) if "run" in tables else {}
        marks={r["mark"]:r["seconds"] for r in db.execute("select * from milestones")}
        if "fleet_events" in tables:
            marks.pop("folio_frame", None)
            for r in db.execute("""select kind,min(us) from fleet_events
                                   where kind in ('fleet_ready','atlas_frame') group by kind"""):
                marks[r[0]]=r[1]/1e6
            for r in db.execute("""select app,min(us) from fleet_events
                                   where kind='app_ready' group by app"""):
                marks[r[0]+"_ready"]=r[1]/1e6
            marks=dict(sorted(marks.items(),key=lambda kv: kv[1] or 0))
        last=db.execute("select id,us from events order by id desc limit 1").fetchone()
        host="host" in tables
        elapsed=last["us"] if last else 0
        if host:
            elapsed=max(elapsed or 0,db.execute("select max(us) from host").fetchone()[0] or 0)
        wal=Path(str(path)+"-wal")
        mtime=wal.stat().st_mtime if wal.exists() and wal.stat().st_size else path.stat().st_mtime
        status="recorded"
        if "finished" in tables:
            status="recorded" if db.execute("select count(*) from finished where ok=1").fetchone()[0] else "incomplete"
        elif "recorder" in tables:
            pid=db.execute("select pid from recorder").fetchone()
            status="live" if pid and Path(f"/proc/{pid[0]}").exists() else "incomplete"
        elif not info.get("early") and "browser_frame" not in marks:
            status="incomplete"
        out=dict(name=path.stem,settings=info,marks=marks,status=status,updated=mtime,
                 seconds=(elapsed or 0)/1e6,count=last["id"] if last else 0,host=host)
        out["spans"]=rows(db,"select id,us,line from events where line glob 'PERF *' or mark is not null order by id limit 100")
        if "pressure" in tables:
            readings=rows(db,"select us,backup_us,cpu_us from pressure order by us")
            sampled=[(b["backup_us"]-a["backup_us"],b["us"]-a["us"]) for a,b in zip(readings,readings[1:]) if a["backup_us"] is not None and b["backup_us"] is not None and b["backup_us"]>=a["backup_us"]]
            if sampled:
                out["restic"]=sum(x for x,y in sampled)/sum(y for x,y in sampled)
            if len(readings)>1:
                out["stall"]=100*(readings[-1]["cpu_us"]-readings[0]["cpu_us"])/(readings[-1]["us"]-readings[0]["us"])
        if mode=="summary":
            return out
        out["series"]=rows(db,"select * from host order by us") if host else []
        out["pressure"]=rows(db,"select * from pressure order by us") if "pressure" in tables else []
        out["kvm"]=rows(db,"select us,sum(exits) exits,sum(pf_taken) faults,sum(io_exits) io,sum(mmio_exits) mmio,sum(tlb_flush) tlb from kvm group by us order by us") if host else []
        out["pauses"]=rows(db,"select * from gaps where silence_s>0 order by silence_s desc limit 12")
        out["components"]=rows(db,"select component,count(*) lines,sum(action='alloc') allocs,sum(case when action='alloc' then bytes when action='free' then -bytes end) net from events where component is not null group by component order by lines desc")
        out["flushes"]=db.execute("select count(*) from events where instr(line,'mapping cache full')>0").fetchone()[0]
        out["errors"]=rows(db,"select id,us,line from events where instr(line,'PERF map=') or instr(line,'_alloc_and_map failed') or instr(line,'illegal READ') or instr(line,'FATAL:') limit 10")
        # The manager emits one line per component. Only expose the current values.
        memory={}
        for r in db.execute("select id,line from events where component='manager' and line like '%] duo %' order by id desc limit 100"):
            m=re.search(r"\] duo (\w+) bytes=(\d+) caps=(\d+)",r[1])
            if m:
                memory.setdefault(m[1],[int(m[2]),int(m[3])])
        if "fleet_launch" in tables:
            latest=rows(db,"select * from fleet_latest order by name")
            memory={r["name"]:[r["used_bytes"],r["used_caps"]] for r in latest}
            out["fleet"]=dict(
                children=latest,
                launches=rows(db,"select * from fleet_launch order by start_us"),
                samples=rows(db,"select * from fleet_samples order by id desc limit 1"),
                input=rows(db,"select * from fleet_actions where lower_us is not null order by begin_us"),
                rom=rows(db,"""select server,object,path,bytes,max(refs) refs from fleet_rom
                               where path glob '*/local/blink_window' or path glob '*/local/desktop_shell'
                                  or path glob '*/local/js_service'
                               group by server,object,path,bytes order by bytes desc"""))
        out["memory"]=memory
        return out

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"):
            return self.send_error(403)
        url=urlsplit(self.path)
        if url.path in FILES:
            path,kind=FILES[url.path]
            content=(UI/path).read_bytes()
        else:
            args={k:v[0] for k,v in parse_qs(url.query).items()}
            paths=files()
            try:
                if url.path=="/api/runs":
                    data=[r for p in paths.values() if (r:=read(p,"summary",{}))]
                    data.sort(key=lambda r:r["updated"],reverse=True)
                elif url.path in ("/api/run","/api/events","/api/allocations") and args.get("name") in paths:
                    data=read(paths[args["name"]],url.path[5:],args)
                else:
                    return self.send_error(404)
            except (ValueError,OverflowError,sqlite3.Error,OSError) as e:
                print(e,flush=True)
                return self.send_error(400)
            content=json.dumps(data).encode()
            kind="application/json"
        self.send_response(200)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)
    def log_message(self,*args):
        pass

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port",type=int,default=8713)
    args=ap.parse_args()
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}",flush=True)
        server.serve_forever()

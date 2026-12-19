"""Typed observations for the Fleet deployment. All timestamps use recorder time."""
import re
import time

SCHEMA = """
CREATE TABLE fleet_clock(origin_ns INTEGER NOT NULL);
CREATE TABLE fleet_events(
    event_id INTEGER PRIMARY KEY REFERENCES events(id), us INTEGER,
    app TEXT, epoch INTEGER, kind TEXT NOT NULL, frame INTEGER,
    dirty_rows INTEGER, raster_us INTEGER, publish_us INTEGER, rpc_us INTEGER
);
CREATE TABLE fleet_rom(
    event_id INTEGER PRIMARY KEY REFERENCES events(id), server TEXT,
    object INTEGER, bytes INTEGER, refs INTEGER, path TEXT
);
CREATE TABLE fleet_samples(
    id INTEGER PRIMARY KEY, label TEXT, begin_us INTEGER, end_us INTEGER
);
CREATE TABLE fleet_children(
    sample INTEGER REFERENCES fleet_samples(id), name TEXT, binary TEXT,
    epoch INTEGER, child_id INTEGER, used_bytes INTEGER, used_caps INTEGER,
    PRIMARY KEY(sample,name)
);
CREATE TABLE fleet_actions(
    label TEXT, begin_us INTEGER, end_us INTEGER, lower_us INTEGER
);
CREATE VIEW fleet_launch AS
SELECT app,epoch,min(us) AS start_us,
    min(us) FILTER (WHERE kind='ready')-min(us) AS worker_us,
    min(us) FILTER (WHERE kind='present' AND frame=1)-min(us) AS frame_us,
    min(us) FILTER (WHERE kind='app_ready')-min(us) AS app_us,
    min(us) FILTER (WHERE kind='retired') AS retired_us,
    count(rpc_us) AS rpc_count, sum(rpc_us) AS rpc_us
FROM fleet_events WHERE epoch IS NOT NULL GROUP BY app,epoch
HAVING count(*) FILTER (WHERE kind IN ('start','restart')) > 0;
CREATE VIEW fleet_latest AS
SELECT * FROM fleet_children WHERE sample=(SELECT max(id) FROM fleet_samples);
"""
MANAGER = re.compile(r"^\[init -> runtime -> manager\] Fleet (.+)$")
UI = re.compile(r"^\[init -> runtime -> fleet -> (\w+)_ui\] (.+)$")
ROM = re.compile(r"^\[([^]]+)\] ROMUSE object=(\d+) bytes=(\d+) refs=(\d+) path=(\S+)$")

HEAP_SCHEMA = """
CREATE TABLE IF NOT EXISTS fleet_heap(
    event_id INTEGER PRIMARY KEY REFERENCES events(id), us INTEGER, child TEXT, phase TEXT,
    pd INTEGER, used INTEGER, total INTEGER, physical INTEGER, external INTEGER,
    native INTEGER, executable INTEGER, heap_limit INTEGER, contexts INTEGER
);
CREATE VIEW IF NOT EXISTS fleet_heap_ready AS
SELECT h.*, l.app,l.epoch
FROM fleet_heap h JOIN fleet_launch l
 ON h.child=case when h.phase='worker' then l.app else l.app||'_ui' end
 AND h.us>=l.start_us+l.worker_us
 AND (l.retired_us IS NULL OR h.us<l.retired_us)
WHERE h.phase='worker' OR (h.phase='window' AND h.us>=l.start_us+l.frame_us
 AND h.us>=l.start_us+coalesce(l.app_us,0));
"""
HEAP = re.compile(r"^\[init -> runtime -> fleet -> (\w+)\] JSHEAP (presented|window|worker) "
                  r"pd=(\d+) used=(\d+) total=(\d+) physical=(\d+) external=(\d+) "
                  r"native=(\d+) executable=(\d+) limit=(\d+) contexts=(\d+)$")

def observe_heap(db, event_id, us, line):
    if m := HEAP.fullmatch(line):
        db.execute("INSERT OR REPLACE INTO fleet_heap VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (event_id,us,m[1],m[2],*map(int,m.groups()[2:])))

class Fleet:
    def __init__(self, db, start):
        self.db = db
        self.active = {}
        db.executescript(SCHEMA + HEAP_SCHEMA)
        db.execute("INSERT INTO fleet_clock VALUES(?)", (start,))

    def observe(self, event_id, us, line):
        if "] JSHEAP " in line:
            observe_heap(self.db,event_id,us,line)
            return
        data = [None]*5
        if m := ROM.fullmatch(line):
            self.db.execute("INSERT INTO fleet_rom VALUES(?,?,?,?,?,?)", (event_id,*m.groups()))
            return
        if m := MANAGER.fullmatch(line):
            if m[1].startswith("ready packages="):
                self.active.clear()
                app, epoch, kind = None,None,"fleet_ready"
            elif p := re.fullmatch(r"(\w+) (start|restart|retired|ready) epoch=(\d+)", m[1]):
                app,kind,epoch = p.groups()
                epoch = int(epoch)
                if kind in ("start","restart"):
                    self.active[app] = epoch
                if kind == "retired" and self.active.get(app) == epoch:
                    self.active.pop(app)
            elif p := re.fullmatch(r"(\w+) rpc .+ us=(\d+)",m[1]):
                app,kind = p[1],"rpc"
                data[-1] = int(p[2])
                epoch = self.active.get(app)
            else:
                return
        elif m := UI.fullmatch(line):
            app,body = m.groups()
            epoch = self.active.get(app)
            if p := re.fullmatch(r"PRESENT frame=(\d+) rows=(\d+) first=\d+ past=\d+ raster_us=(\d+) publish_us=(\d+)",body):
                kind = "present"
                data[:4] = map(int,p.groups())
            elif body == "blink Relay ready" or body.startswith("blink Notes ready total="):
                kind = "app_ready"
            else:
                return
        elif line.startswith("[init -> runtime -> shell] DESK frame=1 "):
            app,epoch,kind = None,None,"atlas_frame"
        else:
            return
        self.db.execute("INSERT INTO fleet_events VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (event_id,us,app,epoch,kind,*data))

def children(report):
    """Parse the nested init report, including compact base-1024 units."""
    child = None
    for line in report.splitlines():
        if m := re.match(r"\+ child (\w+) *\| binary: (\S+) *\| version: (\d+) *\| id: (\d+)",line):
            if child is not None:
                raise ValueError("Incomplete child record")
            child = list(m.groups())
        elif child and (m := re.match(r"\s*\+ (ram|caps)\s*\|.*\| used: *(\d+)([KMG]?)\s*\|",line)):
            expected = "ram" if len(child)==4 else "caps"
            if m[1] != expected:
                raise ValueError("Unexpected resource order")
            child.append(int(m[2])*1024**["","K","M","G"].index(m[3]))
            if len(child) == 6:
                yield child
                child = None
        elif line.startswith("+ child "):
            raise ValueError("Unknown child record")
    if child is not None:
        raise ValueError("Truncated report")

def stamp(db):
    origin, = db.execute("SELECT origin_ns FROM fleet_clock").fetchone()
    return (time.monotonic_ns()-origin)//1000

def snapshot(db,label,begin,end,report):
    with db:
        sample = db.execute("INSERT INTO fleet_samples(label,begin_us,end_us) VALUES(?,?,?)",
                            (label,begin,end)).lastrowid
        db.executemany("INSERT INTO fleet_children VALUES(?,?,?,?,?,?,?)",
                       ((sample,*child) for child in children(report)))

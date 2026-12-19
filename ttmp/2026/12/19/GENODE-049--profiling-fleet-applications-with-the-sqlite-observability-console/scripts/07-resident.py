#!/usr/bin/env python3
"""Sample only the QEMU child of a live Fleet recorder. Emit aggregate KiB, no payloads."""
from pathlib import Path
import csv, re, sqlite3, sys, time

serial = next(Path(__file__).resolve().parents[3].glob("17/GENODE-010--*/sources/local/serial"))
name = sys.argv[1]
if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
    raise SystemExit("expected recorder name")
path = serial / (name + ".db")
end = time.monotonic() + 300  # same startup guard as the replay
while True:
    if time.monotonic() > end:
        raise SystemExit("no live recording")
    if path.is_file():
        db = None
        try:
            db = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)
            pid, origin = db.execute("select pid,origin_ns from recorder,fleet_clock").fetchone()
            if db.execute("select 1 from sqlite_master where name='finished'").fetchone():
                raise SystemExit("recording already finished")
            break
        except (sqlite3.OperationalError, TypeError):
            if db is not None: db.close()
    time.sleep(.2)

parent = Path("/proc") / str(pid)
children = (parent/"task"/str(pid)/"children").read_text().split()
proc, = [p for child in children if (p:=Path("/proc")/child).joinpath("comm").read_text().startswith("qemu-system")]
st = ("VmSize","VmLck","VmPin","VmRSS","RssAnon","RssFile","RssShmem","VmSwap")
fields = ("Size","Rss","Pss","Locked","Swap")
writer = csv.writer(sys.stdout,lineterminator="\n")
writer.writerow(["us","latest_report",*st,*fields,*("memfd_"+k for k in fields)])
while proc.is_dir():
    us = (time.monotonic_ns()-origin)//1000
    phase = db.execute("select label from fleet_samples order by id desc limit 1").fetchone()
    try:
        status = {x[0][:-1]:int(x[1]) for l in (proc/"status").read_text().splitlines()
                  if (x:=l.split()) and x[0][:-1] in st}
        total = dict.fromkeys(fields,0)
        ram = total.copy()
        in_memfd = False
        for line in (proc/"smaps").read_text().splitlines():
            if re.match(r"^[0-9a-f]+-", line):
                in_memfd = "/memfd:" in line
            elif (key:=line.partition(":")[0]) in total:
                amount = int(line.split()[1])
                total[key] += amount
                if in_memfd:
                    ram[key] += amount
        if len(status)!=len(st) or not total["Size"]: break
        writer.writerow([us,phase[0] if phase else "boot",*(status[k] for k in st),*total.values(),*ram.values()])
        sys.stdout.flush()
    except (FileNotFoundError,ProcessLookupError):
        break
    time.sleep(1)  # recorder host sample period
db.close()

#!/usr/bin/env python3
"""Bounded headless desktop trace. Host, KVM, and serial share one monotonic clock."""
import argparse
from pathlib import Path
import json
import select
import signal
import datetime
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
from serial_db import HERE, ingest, writer

TICKS = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")
KVM = ["exits", "pf_taken", "pf_fixed", "io_exits", "mmio_exits",
       "halt_exits", "irq_exits", "insn_emulation", "tlb_flush"]

def host(pid):
    proc = Path("/proc") / str(pid)
    fields = (proc / "stat").read_text().rsplit(") ", 1)[1].split()
    def field(n):
        return int(fields[n-3])
    io = dict(row.split(": ") for row in (proc/"io").read_text().splitlines())
    waits = 0
    for task in (proc/"task").iterdir():
        try:
            waits += int((task/"schedstat").read_text().split()[1])
        except FileNotFoundError:
            pass
    vm = dict(row.split() for row in Path("/proc/vmstat").read_text().splitlines())
    return ((field(14)-field(43))/TICKS, field(15)/TICKS, field(43)/TICKS,
            waits/1e9, field(10), field(12), field(24)*PAGE, int(io["read_bytes"]),
            *(int(vm[key]) for key in ("compact_stall","pgscan_direct","thp_fault_fallback","pswpout")))

def qmp(stream, cmd, **args):
    stream.write(json.dumps({"execute":cmd,"arguments":args}).encode()+b"\n")
    while True:
        obj = json.loads(stream.readline())
        if "error" in obj:
            raise RuntimeError(obj["error"])
        if "return" in obj:
            return obj["return"]

def pressure():
    # The service CPU counter survives changes to the worker PID.
    uid=os.getuid()
    group=Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/restic-crib-backup.service")
    backup=read=write=None
    try:
        backup=int(dict(line.split() for line in (group/"cpu.stat").read_text().splitlines())["usage_usec"])
        read=write=0
        for pid in (group/"cgroup.procs").read_text().split():
            try:
                io=dict(row.split(": ") for row in Path(f"/proc/{pid}/io").read_text().splitlines())
                read+=int(io["read_bytes"])
                write+=int(io["write_bytes"])
            except OSError:
                read=write=None
                break
    except OSError:
        pass
    totals=[]
    for name in ("cpu","io","memory"):
        first=Path("/proc/pressure",name).read_text().splitlines()[0]
        totals.append(int(first.split("total=")[1]))
    return (*totals,backup,read,write)

def sample(db, pid, sock, start, stopped, period=1, block_stats=False):
    with socket.socket(socket.AF_UNIX) as conn:
        # QEMU can preallocate before accepting the monitor connection.
        stream = None
        pending = True
        while not stopped.is_set():
            try:
                h = host(pid)
                load = pressure()
                us = (time.monotonic_ns()-start)//1000
                with writer:
                    db.execute("INSERT INTO pressure VALUES(?,?,?,?,?,?,?)", (us,*load))
                    db.execute("INSERT INTO host VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (us,*h))
                    db.commit()
                if stream is None and sock.exists():
                    conn.connect(str(sock))
                    stream = conn.makefile("rwb", buffering=0)
                if stream and pending and select.select([conn],[],[],0)[0]:
                    if "QMP" not in json.loads(stream.readline()):
                        raise RuntimeError("invalid QMP greeting")
                    pending = False
                    qmp(stream, "qmp_capabilities")
                if stream and not pending:
                    if block_stats:
                        disks = qmp(stream,"query-blockstats")
                        stamp = (time.monotonic_ns()-start)//1000
                        with writer:
                            for disk in disks:
                                vals = disk["stats"]
                                db.execute("INSERT INTO block_reads VALUES(?,?,?,?,?)",
                                    (stamp, disk.get("device"), vals["rd_bytes"],
                                     vals["rd_operations"], vals["rd_total_time_ns"]))
                    reply = qmp(stream,"query-stats",target="vcpu",
                                providers=[{"provider":"kvm","names":KVM}])
                    us = (time.monotonic_ns()-start)//1000
                    with writer:
                        for cpu in reply:
                            values = {v["name"]:v["value"] for v in cpu["stats"]}
                            db.execute("INSERT INTO kvm VALUES("+",".join(["?"]*(len(KVM)+2))+")",
                                       (us,cpu["qom-path"],*(values.get(k) for k in KVM)))
                        db.commit()
            except (OSError,ValueError,RuntimeError) as exc:
                if not stopped.is_set():
                    print("Sampler ended:",exc,flush=True)
                return
            stopped.wait(period)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", type=str)
    ap.add_argument("--image", default="../desk-hw.img")
    ap.add_argument("--cpus", type=int, default=2)
    ap.add_argument("--ram", type=int, default=8192, help="MiB")
    ap.add_argument("--prealloc",action="store_true")
    ap.add_argument("--memfd",action="store_true")
    ap.add_argument("--window",action="store_true")
    ap.add_argument("--early",action="store_true",help="stop at init for the memory-size control")
    ap.add_argument("--sample-ms",type=int,default=1000,help="host and KVM counter sample period")
    ap.add_argument("--block-stats",action="store_true",help="also sample QMP disk read counters")
    ap.add_argument("--fleet", action="store_true", help="record the Fleet operator deployment until QEMU exits")
    ap.add_argument("--overlay", default="", help="writable qcow2 overlay")
    a = ap.parse_args()
    if a.fleet and a.early:
        ap.error("select either Fleet or the early init control")
    if a.sample_ms <= 0:
        ap.error("sample period must be positive")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",a.name):
        ap.error("expected a simple run name")
    dest = HERE.parents[1]/"sources/local/serial"
    dest.mkdir(parents=True,exist_ok=True)
    path = dest/(datetime.datetime.now().strftime("web-%Y%m%d-%H%M%S-%f.db") if a.window else a.name+".db")
    sock = Path("../"+a.name+".qmp")
    if sock.exists() or path.exists():
        ap.error("run name already exists")
    os.umask(0o077)
    if a.memfd:
        backend = "memfd-prealloc" if a.prealloc else "memfd"
    else:
        backend = "prealloc" if a.prealloc else "demand"
    args = ["bash",str(HERE.parent/"03-boot.sh"),a.image,a.name,a.overlay,str(a.cpus),
            str(a.ram),backend,str(sock),"gtk" if a.window else "none"]
    if a.fleet:
        args.extend(["","fleet"])
    with sqlite3.connect(path, check_same_thread=False, timeout=30) as db:
        db.executescript((HERE/"schema.sql").read_text())
        db.execute("PRAGMA synchronous=NORMAL")
        if a.block_stats:
            db.execute("CREATE TABLE block_reads(us INTEGER,device TEXT,bytes INTEGER,ops INTEGER,ns INTEGER)")
        db.execute("CREATE TABLE run(settings TEXT)")
        db.execute("INSERT INTO run VALUES(?)",(json.dumps(vars(a)),))
        db.execute("CREATE TABLE host(us INTEGER PRIMARY KEY,user_s,system_s,guest_s,runqueue_s,minflt,majflt,rss,read_bytes,compact_stall,pgscan_direct,thp_fallback,pswpout)")
        db.execute("CREATE TABLE pressure(us INTEGER PRIMARY KEY,cpu_us,io_us,memory_us,backup_us,backup_read,backup_write)")
        db.execute("CREATE TABLE kvm(us,cpu,"+",".join(KVM)+")")
        db.commit()
        if a.window:
            link = path.with_suffix(".link")
            link.symlink_to(path.name)
            link.replace(dest/"latest.db")
        print(path,flush=True)
        start=time.monotonic_ns()
        observe = None
        if a.fleet:
            from fleet_db import Fleet
            observe = Fleet(db,start).observe
            db.commit()
        with subprocess.Popen(args, stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as child:
            db.execute("CREATE TABLE recorder(pid)")
            db.execute("INSERT INTO recorder VALUES(?)",(os.getpid(),))
            db.commit()
            done=threading.Event()
            sampler=threading.Thread(target=sample,args=(db,child.pid,sock,start,done,a.sample_ms/1000,a.block_stats),daemon=True)
            sampler.start()
            wanted={"init"} if a.early else {"folio_frame","browser_frame"}
            def finish(mark):
                wanted.discard(mark)
                return not wanted
            watchdog=threading.Timer(300,child.terminate)
            if not a.window and not a.fleet:
                watchdog.start()
            def stop(signum,frame):
                child.terminate()
            signal.signal(signal.SIGTERM,stop)
            signal.signal(signal.SIGHUP,stop)
            try:
                ingest(db,child.stdout,"live",start,echo=a.window or a.fleet,
                       finish=None if a.window or a.fleet else finish,observe=observe)
            finally:
                done.set()
                watchdog.cancel()
                if child.poll() is None:
                    child.terminate()
                sampler.join(timeout=2)
        if a.fleet:
            wanted = {"atlas_frame","fleet_ready"} - {r[0] for r in db.execute("SELECT DISTINCT kind FROM fleet_events")}
            if child.returncode:
                wanted.add("clean exit")
        print(path)
        for row in db.execute("select * from milestones"):
            print(*row)
        db.execute("CREATE TABLE finished(ok INTEGER)")
        db.execute("INSERT INTO finished VALUES(?)",(int(not wanted or (a.window and not a.fleet)),))
        db.commit()
        if wanted and not a.window:
            raise SystemExit("Missing "+str(wanted))

if __name__=="__main__":
    main()

#!/usr/bin/env python3
"""Ingest unclocked serial logs, boot TSVs, or a live QEMU stdout stream."""
import argparse
import threading

writer = threading.Lock()
import importlib.util
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time
import datetime

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
parser_path = next(ROOT.glob("GENODE-006--*/scripts/10-ram-dataspaces/ram_trace.py"))
spec = importlib.util.spec_from_file_location("ram_trace", parser_path)
ram = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ram
spec.loader.exec_module(ram)

ANSI = re.compile(r"\x1b\[[0-9;]*m")
LABEL = re.compile(r"^\[(init(?: -> [^\]]+)?)\] (.*)")
MILESTONES = {
    "loader": "Bender Version", "cpu": "CPU(s) detected",
    "user_space": "Booting all finished, dropped to user space",
    "init": "assigned to init", "timer": "[init -> timer]",
    "storage_scan": "port scan:", "browser_pd": "RDS browser 1 open 0",
    "browser_start": "web_browser started ", "browser_frame": "web_browser content frame ",
    "folio_frame": "blink Blink first frame",
}

def event(us, raw):
    text = ANSI.sub("", raw.decode("utf-8", "replace").strip("\r\n"))
    match = ram.EVENT.fullmatch(text)
    label = LABEL.match(text)
    component = label[1].split(" -> ")[-1] if label else None
    seq = action = size = None
    if match:
        component, seq, action, size = match.groups()
    mark = next((key for key, phrase in MILESTONES.items() if phrase in text), None)
    if mark == "folio_frame" and " -> fleet -> " in text:
        mark = None
    return us, text, component, seq, action, size, mark

FIELD = re.compile(r"(?:^|\s)([a-zA-Z_]\w*)=(-?\d+|[a-zA-Z_]+)(?=\s|$)")

def ingest(db, stream, mode, start=None, echo=False, finish=None, observe=None):
    started = time.monotonic_ns() if start is None else start
    last = started
    for raw in stream:
        now = time.monotonic_ns()
        if mode == "tsv":
            stamp, raw = raw.split(b"\t", 1)
            us = int(stamp)
        else:
            us = (now - started) // 1000 if mode == "live" else None
        row = event(us, raw)
        with writer:
            result = db.execute("INSERT INTO events(us,line,component,seq,action,bytes,mark) VALUES(?,?,?,?,?,?,?)", row)
            if observe:
                observe(result.lastrowid, us, row[1])
            if row[4] is None:
                for key, val in FIELD.findall(row[1]):
                    if val.lstrip("-").isdigit() and -(2**63) <= int(val) < 2**63:
                        val = int(val)
                    db.execute("INSERT INTO metrics VALUES(?,?,?)", (result.lastrowid, key, val))
            # For live data publish every normal line. Batch RDS bursts up to one
            # second of incoming lines to avoid a transaction per traced page.
            if (mode == "live" and not row[4]) or now - last >= 1_000_000_000:
                db.commit()
                last = now
        if row[-1] and finish and finish(row[-1]):
            break
        if echo and not row[4]:
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()
    with writer:
        db.commit()

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("database", type=Path)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path)
    source.add_argument("--tsv", type=Path)
    source.add_argument("--run", nargs=argparse.REMAINDER, help="run QEMU, record stdout and echo non-RDS lines")
    args = ap.parse_args()
    path = args.database
    path.parent.mkdir(parents=True, exist_ok=True)
    latest = None
    if args.run and path.is_dir():
        latest = path / "latest.db"
        path = path / datetime.datetime.now().strftime("web-%Y%m%d-%H%M%S-%f.db")
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with sqlite3.connect(path) as db:
        db.executescript((HERE / "schema.sql").read_text())
        if args.run:
            db.execute("PRAGMA synchronous=NORMAL")
            if latest:
                link = path.with_suffix(".link")
                link.symlink_to(path.name)
                link.replace(latest)
            start = time.monotonic_ns()
            print("Serial database:", path, flush=True)
            with subprocess.Popen(args.run, stdout=subprocess.PIPE) as child:
                def stop(signum, frame):
                    child.terminate()
                signal.signal(signal.SIGTERM, stop)
                signal.signal(signal.SIGHUP, stop)
                try:
                    ingest(db, child.stdout, "live", start, True)
                finally:
                    if child.poll() is None:
                        child.terminate()
                return child.wait()
        with (args.log or args.tsv).open("rb") as stream:
            ingest(db, stream, "tsv" if args.tsv else "log")

if __name__ == "__main__":
    sys.exit(main())

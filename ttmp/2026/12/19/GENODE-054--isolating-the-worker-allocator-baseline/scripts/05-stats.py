#!/usr/bin/env python3
"""Compare guest manager timings from the counterbalanced status fixture."""
import csv
from math import ceil
from pathlib import Path
import sqlite3
from statistics import median

out=Path(__file__).resolve().parents[1]/"sources"
serial=next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))
rows=[]
for name, allocator in zip("abcd",("jemalloc","slab","slab","jemalloc")):
    run="lat54"+name
    with sqlite3.connect((serial/(run+".db")).as_uri()+"?mode=ro",uri=True) as db:
        ready,=db.execute("SELECT worker_us FROM fleet_launch WHERE app='vault'").fetchone()
        queries=[r[0] for r in db.execute("SELECT rpc_us FROM fleet_events WHERE kind='rpc' AND app='vault' ORDER BY event_id")]
        # The fixture bridge attaches once. The first explicit status call warms
        # the method and verifies its return. Only the next 100 calls are timed.
        assert len(queries)==102, (run,len(queries))
        calls=queries[2:]
        print(run,allocator,"ready us",ready,"RPC us median",median(calls),
              "p95",sorted(calls)[ceil(.95*len(calls))-1],"max",max(calls))
        rows.extend((run,allocator,ready,i,value) for i,value in enumerate(calls,1))
with (out/"status.csv").open("w",newline="") as stream:
    w=csv.writer(stream,lineterminator="\n")
    w.writerow(["run","allocator","worker_ready_us","call","rpc_us"])
    w.writerows(rows)

#!/usr/bin/env python3
"""Compare two closed diagnostic boots on exact byte counts. Run after 08-symbolize."""
import csv
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
out = here.parent/"sources"
sys.path.insert(0,str(next(here.parents[2].glob("18/GENODE-013--*/scripts/console"))))
from server import read, files

def collect(name):
    result = {}
    def add(key, value):
        assert key not in result
        result[key] = value

    path = files()[name]
    assert read(path,"summary",{})["status"] == "recorded"
    data = read(path,"allocations",{})
    for report in data["samples"]:
        if report["label"] not in ("full","stopped","held","repeat"):
            continue
        label = report["label"]
        add((label,"fleet"),sum(c["used_bytes"] for c in report["children"]))
        add((label,"rss"),report["host"]["rss"])
        if label!="full":
            continue
        for child in report["children"]:
            if child["binary"]!="blink_window":
                continue
            key = child["name"]
            def match(row):
                return row["name"]==key and row["epoch"]==child["epoch"] and row["us"]<=report["end_us"]
            add((key,"full"),child["used_bytes"])
            signals = [s for s in data["signals"] if match(s)]
            for stage in ("html","platform","frame1"):
                record, = [s for s in signals if s["kind"]=="pd" and s["phase"]==stage]
                add((key,stage),record["pd"])
            heap, = [s for s in signals if s["kind"]=="heap" and s["frame"]==1]
            add((key,"js_used"),heap["used"])
            calls = [r for r in data["requests"] if match(r)]
            code, = [r for r in calls if r["site"]=="V8 code range"]
            add((key,"code_request"),code["bytes"])
            add((key,"platform_minus_html"),result[key,"platform"]-result[key,"html"])
            add((key,"other_anon"),sum(r["bytes"] for r in calls if r["anonymous"])-code["bytes"])
    return result

a,b=map(collect,sys.argv[1:3])
assert a.keys()==b.keys()
with (out/"code-range.csv").open("w",newline="") as stream:
    rows=csv.writer(stream,lineterminator="\n")
    rows.writerow(("subject","metric",*sys.argv[1:3],"reduction_bytes"))
    for k in sorted(a):
        diff=a[k]-b[k]
        rows.writerow((*k,a[k],b[k],diff))
        if k[1] in ("code_request","full","platform_minus_html","fleet","rss"):
            print(*k,a[k]/2**20,b[k]/2**20,diff/2**20)

#!/usr/bin/env python3
"""Verify a probe.sh log and write a compact, reproducible evidence record."""
from pathlib import Path
import re
import sys
from ram_trace import parse, EVENT, POOL


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def digest(text, pattern):
    result = re.search(pattern, text, re.M)
    require(result, "Missing build or run-tool archive digest")
    return result[1]


def main():
    with Path(sys.argv[1]).open(encoding="utf-8", errors="replace", newline="\n") as stream:
        lines = [line.rstrip("\r\n") for line in stream]
    text = "\n".join(lines)
    kernel = digest(text, r"^([0-9a-f]{64})  .+/bin/sel4-pc$")
    private = digest(text, r"^([0-9a-f]{64})  .+/bin/core-sel4\.a$")
    stock = digest(text, r"^Selector test original ([0-9a-f]{64})  ")
    staged = digest(text, r"^Selector test staged +([0-9a-f]{64})  ")
    require(private == staged != stock, "Boot link did not use the private core")
    banner = "Physical memory per PD at most: 256M"
    require(banner in lines and "Run script execution successful." in lines, "Unverified guest")
    markers = (
        "[init -> browser] RAM probe begin",
        "[init -> browser] RAM probe live requested=4097 actual=8192",
        f"[init -> browser] RAM probe live requested={POOL} actual={POOL}",
        "[init -> browser] RAM probe PASS",
    )
    require(all(m in lines for m in markers), "Missing guest checks")
    snapshots = [parse(lines, through=m) for m in markers]
    require(all(len(s) == 1 and s[0]["pd"] == "browser" for s in snapshots), "Unexpected subject")
    start, small, large, end = [s[0] for s in snapshots]
    require([s["sequence"] - start["sequence"] for s in (small, large, end)] == [1, 3, 4],
            "Expected only two successful alloc/free pairs")
    before = start["live_bytes"]
    require([s["live_bytes"] - before for s in (small, large, end)] == [8192, POOL, 0],
            "Live-byte deltas differ from the PD's measured sizes")
    require(large["live_512_mib_bytes"] == POOL and not end["live_512_mib_bytes"],
            "Wrong 512 MiB balance")
    print("GENODE-006 private RAM dataspace control under seL4 x86-64")
    print(f"kernel {kernel}\noriginal_core {stock}\nstaged_core {staged}")
    print(banner)
    for line in lines:
        if line in markers or EVENT.fullmatch(line):
            print(line)
    print(f"startup={before} small={small['live_bytes']} large={large['live_bytes']}"
          f" retained={end['live_bytes']} peak={end['peak_bytes']}")
    print("PASS. No event for the denied request. Both successful allocations were released.")


if __name__ == "__main__":
    main()

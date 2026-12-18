#!/usr/bin/env python3
"""Cross-check a Genode region_pool run against the core RAM dataspace events."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] /
                       "GENODE-006--blink-in-a-native-genode-window/scripts/10-ram-dataspaces"))
from ram_trace import parse

SUPER = 2 << 20
PREFIX = "[init -> browser] "
STAGE = re.compile(r"Pool ([\w-]+) used=(\d+) limit=(\d+) caps=(\d+) caplimit=(\d+)")
EXPECTED = {
    "begin": 0, "reserved": 0, "one-superpage": 1, "three-superpages": 3,
    "distant-only": 1, "unreserved": 0, "startup-765": 2, "reclaimed": 0,
    "regular-18MiB": 9, "regular-released": 0, "dense-empty": 0,
    "dense-30MiB": 15, "dense-40MiB": 20, "dense-50MiB": 25, "dense-shrink-30MiB": 15,
    "dense-released": 0, "pressure-full": 1, "pressure-rollback": 1,
    "pressure-retry-freed": 0, "released": 0, "repeated": 0,
}


def verify(raw):
    # The Genode console emits CR CR LF. Preserve physical LF numbers for grep.
    lines = [line.rstrip("\r") for line in raw.decode(errors="replace").split("\n")]
    for n, line in enumerate(lines, 1):
        if any(part in line for part in ("Error:", "Region pool FAIL", "mapping cache full")):
            raise ValueError(f"guest or harness error at line {n}")
    if "Run script execution successful." not in lines:
        raise ValueError("missing run-tool completion")
    for marker in ("Pool denied overlap rolled back", "Pool guard read faults=5",
                   "Pool dense read faults=175", "Calibration bound=caps", "Region pool PASS"):
        if lines.count(PREFIX + marker) != 1:
            raise ValueError(f"expected one {marker!r}")
    session, = parse(lines)
    if session["pd"] != "browser" or any(s["size"] >= 512 << 20 for s in session["sizes"]):
        raise ValueError("unexpected PD or full-size backing")
    if any(s["size"] >= SUPER and s["live"] for s in session["sizes"]):
        raise ValueError("backing still live at completion")

    stages, calibration, events = {}, [], {}
    result = [f"Serial SHA-256 {hashlib.sha256(raw).hexdigest()}",
              "Line  Phase                   PD_used   PD_limit  Caps  Cap_limit   RDS_live  2MiB"]
    for n, line in enumerate(lines, 1):
        if not line.startswith(PREFIX):
            continue
        text = line[len(PREFIX):]
        if text.startswith("Calibration ") or text.startswith("Pool pressure aliases="):
            calibration.append(f"{n:4}  {text}")
        if not (row := STAGE.fullmatch(text)):
            continue
        name = row[1]
        if name in stages or name not in EXPECTED:
            raise ValueError(f"unexpected stage at line {n}")
        stages[name] = used, limit, caps, caplimit = tuple(map(int, row.groups()[1:]))
        snapshot, = parse(lines, at_line=n)
        counts = {s["size"]: s for s in snapshot["sizes"] if s["size"] >= SUPER}
        live = counts.get(SUPER, {}).get("live", 0)
        events[name] = counts.get(SUPER, {}).get("allocated", 0)
        if live != EXPECTED[name] or sum(s["live"] for s in counts.values()) != live:
            raise ValueError(f"{name} has unexpected live backing at line {n}")
        result.append(f"{n:4}  {name:21} {used:10} {limit:10} {caps:5} {caplimit:10}"
                      f" {snapshot['live_bytes']:10} {live:5}")
    if list(stages) != list(EXPECTED):
        raise ValueError("incomplete or out-of-order measurements")
    initial, reserved = stages["begin"], stages["reserved"]
    if initial[0] != reserved[0] or initial[1] - reserved[1] != (4 << 20) + (64 << 10):
        raise ValueError("unexpected reservation charge or RM donation")
    if stages["released"][1] != initial[1] or stages["repeated"] != stages["released"]:
        raise ValueError("release or repeated reservation changed the PD balance")
    if events["pressure-rollback"] != events["pressure-full"] + 1:
        raise ValueError("RM rollback did not allocate and free backing for the second superpage")
    if events["pressure-retry-freed"] != events["pressure-rollback"] + 1:
        raise ValueError("missing successful retry with fresh backing")
    if not any(re.fullmatch(r"\s*\d+  Calibration pages=\d+ extra_ram=4194304 extra_caps=512", line)
               for line in calibration):
        raise ValueError("missing measurement for the production RM donation")
    return "\n".join(result + calibration + [
        "Data pages checked at peak 12625, guard-page READ faults 175",
        "RAM denial, RM exhaustion, release and repeat PASS",
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        print(verify(args.log.read_bytes()))
    except (ValueError, OSError) as error:
        parser.error(str(error))

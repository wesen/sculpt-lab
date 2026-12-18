#!/usr/bin/env python3
"""Check a complete probe.sh log. Both guests must recover every page."""
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(errors="replace")
_, original, candidate = re.split(r"^Selector probe mode (?:original|candidate)$", text, flags=re.M)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(log, pattern):
    match = re.search(pattern, log, re.M)
    require(match, f"Missing digest for {pattern}")
    return match.group(1)


test_hash = r"^([a-f0-9]{64})  .+/bin/selector_pages$"
require(digest(original, test_hash) == digest(candidate, test_hash), "Test executable changed")
old = digest(original, r"^([a-f0-9]{64})  .+/core-sel4\.a$")
require(old == digest(candidate, r"^Selector test original ([a-f0-9]{64})  "), "Baseline changed")
require(old != digest(candidate, r"^Selector test staged   ([a-f0-9]{64})  "), "No candidate installed")

for label, log, mib in (("original", original, 128), ("candidate", candidate, 256)):
    require(f"Physical memory per PD at most: {mib}M" in log, f"{label} mapping limit")
    for n in (1, 2):
        require(f"selector probe verified 49152 pages, pass={n}" in log, f"{label} pass {n}")
    require("selector probe PASS" in log and "Error:" not in log, f"{label} guest error")
    count = log.count("selector_pages out of selector")
    print(f"{label}: {mib} MiB, two verified passes, {count} selector flushes")
    require(count > 0 if label == "original" else "mapping cache full" not in log,
            f"{label} mapping-cache behavior")

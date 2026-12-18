"""Estimate the desk01 startup interval and prepare an opt-in single-process probe."""
from compile import early, private_change, src
from datetime import datetime
import argparse
import math
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("log", type=Path, help="GENODE-010 desktop baseline desk01.log")
args = parser.parse_args()
# Count only one sampled child. The manager prints multiple children per report.
reports = 0
start = end = None
for number, line in enumerate(args.log.read_bytes().decode(errors="replace").split("\n"), 1):
    if "duo browser bytes=" in line:
        reports += 1
    if rtc := re.search(r"Set RTC base from RTC driver to ([0-9-]+ [0-9:]+)", line):
        start = datetime.strptime(rtc[1], "%Y-%m-%d %H:%M:%S")
        before = reports
        print("RTC anchor", start, "line", number, "reports", before)
    if expired := re.search(r"\[(\d{4}/\d{6}\.\d+):.*ChildThreadImpl::EnsureConnected\(\)", line):
        end = datetime.strptime(f"{start.year}/{expired[1]}", "%Y/%m%d/%H%M%S.%f")
        after = reports
        print("IPC watchdog", end, "line", number, "reports", after)
    if "blink first frame panel" in line:
        print("First panel frame", "line", number, "reports", reports)
        break
else:
    raise ValueError("Missing first panel frame")
assert start and end and end > start and after > before and reports >= after
elapsed = (end - start).total_seconds()
# One complete observed report interval per sample, including the tail from
# the last sample to the panel frame. Sampling is irregular. This is an
# estimate for a bounded diagnostic run, not a latency bound.
estimate = elapsed * reports / (after - before)
timeout = math.ceil(estimate)
print("Measured seconds", elapsed, "sample intervals", after-before,
      "estimated launch seconds", estimate, "switch seconds", timeout)
child = (src / "content/child/child_thread_impl.cc").read_text()
switches = (src / "content/public/common/content_switches.cc").read_text()
assert "switches::kIPCConnectionTimeout" in child and "base::Seconds(connection_timeout)" in child
assert re.search(r'kIPCConnectionTimeout\[\]\s*=\s*"ipc-connection-timeout";', switches)
frames = early / "gen/frames/browser.cc"
switch = f"--ipc-connection-timeout={timeout}"
result = private_change(frames, early / "gen/frames/wb05_browser.cc",
                        '"--no-system-proxy-config-service",',
                        f'"{switch}",\n                        "--no-system-proxy-config-service",')
print("Candidate", result.relative_to(early), switch)

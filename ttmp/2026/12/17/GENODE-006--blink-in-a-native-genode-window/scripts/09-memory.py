"""Print one complete Sculpt state report. Input is the diagnostic serial log."""
import argparse
from pathlib import Path
import re

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("profile", choices=["duo", "desktop", "browser"])
ap.add_argument("log", type=Path)
ap.add_argument("--through", help="Stop before the first line containing this text")
ap.add_argument("--after", help="Require a complete report after this literal marker")
args = ap.parse_args()
wanted = {
    "duo": ["html_alpha", "html_beta", "depot_rom"],
    "browser": ["browser", "depot_rom"],
    "desktop": ["browser", "panel", "js_store", "js_console", "js_monitor", "js_notices", "js_bus", "depot_rom"],
}[args.profile]
# This manager emits each child at most once and js_bus last on the
# desktop. Restarted children can move to the front. The two smaller
# deployments end at depot_rom. Reject incomplete and duplicate groups.
terminator = "js_bus" if args.profile == "desktop" else "depot_rom"
item = re.compile(r"\] duo (\w+) bytes=(\d+) caps=(\d+)")
found = args.after is None
ended = args.through is None
report = {}
last = None
for number, line in enumerate(args.log.read_text(errors="replace").splitlines(), 1):
    if not found:
        found = args.after in line
        continue
    if args.through is not None and args.through in line:
        ended = True
        break
    match = item.search(line)
    if not match:
        continue
    name, ram, caps = match.groups()
    if name not in wanted:
        continue
    if not report:
        start = number
    if name in report:
        report[name] = 0, 0
    else:
        report[name] = int(ram), int(caps)
    if name == terminator:
        if report.keys() == set(wanted) and all(ram for ram, _ in report.values()):
            last = start, number, report.copy()
        report.clear()
if not found or not ended or last is None:
    raise SystemExit("No complete report between the requested markers")
start, end, report = last
print(f"{args.log.name} lines {start}–{end} in display order")
print(f"{'Component':<16} {'RAM bytes':>12} {'MiB':>10} {'caps':>6}")
def show(name, ram, caps):
    print(f"{name:<16} {ram:>12} {ram / (1<<20):>10.2f} {caps:>6}")

for name in wanted[:-1]:
    show(name, *report[name])
for label, names in (("App subtotal", wanted[:-1]), ("depot_rom", ["depot_rom"]), ("Selected total", wanted)):
    show(label, *(sum(report[name][i] for name in names) for i in (0, 1)))

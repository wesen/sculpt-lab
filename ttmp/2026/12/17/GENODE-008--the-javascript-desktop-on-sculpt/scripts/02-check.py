"""Check guest serial order for the real Folio replay and extract a reviewable trace."""
import argparse
from pathlib import Path
import re

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("serial", type=Path)
cli.add_argument("--cold", action="store_true")
args = cli.parse_args()
lines = re.sub(r"\x1b\[[0-9;]*[mK]", "", args.serial.read_text()).splitlines()
assert any("Booting all finished, dropped to user space" in s for s in lines)
assert any("Genode sculpt-" in s for s in lines)
selected = []
for line in lines:
    if not re.search(r"-> (?:js_(?:console|monitor|store|notices|bus)|panel)\] ", line):
        continue
    if "Error:" in line or "FATAL" in line or "different context" in line:
        raise SystemExit(line)
    if "Warning:" not in line:
        selected.append(line)

for service in ["store", "monitor", "console", "notices"]:
    launches = sum("standalone V8" in s and f"role={service}" in s for s in selected)
    expected = 2 if not args.cold and service == "store" else 1
    assert launches == expected, (service, launches, expected)

for marker in ["blink starting panel", "Blink main world bound",
               "Blink retained the application model and DOM element",
               "Blink state callback ran in the original main world",
               "blink Folio mounted", "blink first frame panel"]:
    assert sum(marker in s for s in selected) == 1, marker
assert sum("model and DOM identity verified" in s for s in selected) == sum(
    "blink collection revision=" in s for s in selected)

if args.cold:
    steps = ["restore revision=5 items=3", "blink collection revision=5 items=3",
             "blink view Console", "js_console] evaluated seq=1"]
    assert not any("committed bytes=" in s for s in selected)
else:
    steps = ["restore revision=0 items=0", "blink collection revision=0 items=0"]
    for i in range(1, 4):
        steps += [f"js_store] save revision={i} items={i}",
                  f"blink collection revision={i} items={i}"]
    steps += ["blink view Console"]
    steps += [f"js_console] evaluated seq={i}" for i in range(1,4)]
    steps += ["edit revision=4 items=3", "blink collection revision=4 items=3",
              "js_console] evaluated seq=4", "blink view System", "blink view Library",
              "restore revision=4 items=3", "replay revision=4 items=3",
              "edit revision=5 items=3", "blink collection revision=5 items=3",
              "blink view System"]
    assert sum("committed bytes=" in s for s in selected) == 5
    for i in range(6):
        assert any(f"js_notices] notice revision={i} " in s for s in selected), i

cursor = iter(selected)
for step in steps:
    assert any(step in s for s in cursor), step
for line in lines:
    if re.search(r"^(?:[0-9a-f]{64}  |blink_window NEEDED|js_service NEEDED|Checked |\d+ .*\.sha256|Booting all finished|Genode sculpt-|boot module 'init'|boot module 'sandbox[.]lib[.]so'|.*using boot framebuffer:)", line):
        print(line)
for line in selected:
    print(line)
for warning in ["mapping cache full", "minherit: minherit not implemented",
                "attempt to handle the same signal context twice", "munmap: failed"]:
    print("warning count", repr(warning), sum(warning in line for line in lines))
print("PASS", "cold startup" if args.cold else "interaction, restart and subsequent save")

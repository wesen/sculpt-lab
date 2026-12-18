"""Check the guest log and print a small, ordered, independently reviewable trace."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("log", type=Path)
args = parser.parse_args()
lines = re.sub(r"\x1b\[[0-9;]*[mK]", "", args.log.read_text()).splitlines()
assert any('Booting all finished, dropped to user space' in text for text in lines)
assert any('Genode sculpt-' in text for text in lines)
for role in ("alpha", "beta"):
    marker = f"-> html_{role}] "
    messages = [line.split(marker)[1] for line in lines if marker in line]
    assert not any('Error:' in text or 'FATAL' in text for text in messages), role
    for event in ("Blink controller and V8 initialized", "Blink main world bound",
                  "Blink retained the application model and DOM element",
                  "Blink state callback ran in the original main world",
                  "Blink first frame, paint ops", "first frame " + role):
        assert sum(event in message for message in messages) == 1, (role, event)
    verified = sum("model and DOM identity verified" in msg for msg in messages)
    assert verified == 1 + sum("blink submit " in msg for msg in messages)
    used = [tuple(map(int, r.groups())) for line in lines
            if (r := re.search(rf"duo html_{role} bytes=(\d+) caps=(\d+)", line))]
    print(role, "maximum sampled bytes and associated caps", *max(used))
    print(role, "final nonzero sample", *[r for r in used if r[0]][-1])
expected = [
    "submit Alpha count=42 amount=1",
    "submit Alpha count=43 amount=1",
    "submit Alpha count=50 amount=7",
    "submit Beta count=110 amount=10",
    "closing beta",
    "duo html_beta exited=0",
    "submit Alpha count=57 amount=7",
    "submit Alpha count=64 amount=7",
]
events = iter(lines)
for event in expected:
    assert any(event in text for text in events), event
print("mapping cache flushes", sum("mapping cache full" in text for text in lines))
shown_exit = False
for line in lines:
    if "duo html_beta exited=" in line:
        if shown_exit:
            continue
        shown_exit = True
    elif not re.search(r"Booting all finished|Genode sculpt-|GPT Partition 3|html_(alpha|beta)\] (?:blink |Warning: AllocPages)", line):
        continue
    print(line)
print("PASS two independent documents, native callback identity, input and survival")

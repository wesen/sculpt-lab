"""Check the edited-amount and pointer test, with the screen crops that isolate Beta."""
from pathlib import Path
import re
import subprocess
import sys

log = Path(sys.argv[1])
frames = log.parent / "screenshots" if len(sys.argv) == 2 else Path(sys.argv[2])
initial = {}
loaded = set()
events = []
for line in log.read_text(errors="replace").splitlines():
    if re.search(r"illegal (READ|WRITE)|_Fault_UserException|exception .*pager_object", line):
        raise ValueError(line)
    if match := re.search(r"html_(alpha|beta)\] native loaded (alpha|beta)", line):
        child, role = match.groups()
        assert child == role and role in initial and role not in loaded, line
        loaded.add(role)
    if match := re.search(r"html_(alpha|beta)\] native (alpha|beta) count=(\d+) amount=(\d*) status=(.*)", line):
        child, role, count, amount, status = match.groups()
        assert child == role, line
        if role not in initial:
            initial[role] = (count, amount, status)
        else:
            assert loaded == {"alpha", "beta"}, line
            events.append((role, count, amount, status))
    if match := re.search(r'child "html_(alpha|beta)" exited with exit value (-?\d+)', line):
        events.append((match[1], "exit", match[2]))

assert initial == {"alpha": ("41", "1", "Ready"), "beta": ("100", "10", "Ready")}, initial
assert events == [
    ("beta", "100", "1", "Ready"),
    ("beta", "100", "", "Ready"),
    ("beta", "100", "", "Ready"),
    ("beta", "100", "7", "Ready"),
    ("beta", "107", "7", "Input received"),
    ("alpha", "42", "1", "Input received"),
    ("alpha", "exit", "0"),
    ("beta", "114", "7", "Input received"),
    ("beta", "exit", "0"),
], events
print("Beta empty, unchanged on Enter, then 7 and 107. Alpha 42, exit 0. Beta 114, exit 0.")

def pixels(name, left):
    # Same client geometry as the original duo trace. Ignore title and desktop chrome.
    raw = subprocess.check_output(["convert", frames / (name + ".png"), "-crop",
                                   f"464x480+{left}+140", "+repage", "-depth", "8", "rgb:-"])
    assert len(raw) == 464 * 480 * 3
    return raw

def clients(name):
    return [pixels(name, x) for x in (24, 536)]

empty = clients("edit-beta-02-backspace")
assert empty == clients("edit-beta-03-ret")
edited = clients("edit-beta-05-ret")
clicked = clients("click-alpha-01-frame")
survivor = clients("edited-close-02-ret")
assert empty[0] == edited[0] and empty[1] != edited[1]
assert edited[0] != clicked[0] and edited[1] == clicked[1]
assert clicked[0] != survivor[0] and clicked[1] != survivor[1]
print("Client RGB checks passed for the empty form, edited submission, pointer and survivor.")

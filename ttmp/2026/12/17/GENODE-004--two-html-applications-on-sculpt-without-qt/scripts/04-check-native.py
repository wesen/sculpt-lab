"""Verify the standard two-client sequence. Supply one kernel and its serial log."""
import argparse
import importlib.util
from pathlib import Path
import re
import sys

ticket = Path(__file__).resolve().parents[1]
previous = ticket.parent / "GENODE-003--two-independent-html-applications-on-sculpt"
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("kernel", choices=["hw","sel4"])
cli.add_argument("log", type=Path)
cli.add_argument("--frames", type=Path, default=ticket/"sources/screenshots")
args = cli.parse_args()
lines = args.log.read_text(errors="replace").splitlines()

loads = set()
closed = set()
exited = set()
events = []
samples = {}
starts = {"alpha": (41,1), "beta": (100,10)}
initial = set()
for n,line in enumerate(lines,1):
    if re.search(r"illegal (READ|WRITE)|_Fault_UserException|exception .*pager_object",line):
        raise ValueError(f"fault on line {n}: {line}")
    if m := re.search(r"manager\] duo (html_alpha|html_beta|depot_rom) bytes=(\d+) caps=(\d+)",line):
        name,used,caps = m.groups()
        samples[name] = (int(used),int(caps))
    if m := re.search(r"html_(alpha|beta)\] native (alpha|beta) count=(\S+) amount=(\S+) status=(.*)",line):
        child,role,value,amount,status = m.groups()
        start,step = starts[role]
        assert child==role and role not in closed and int(amount)==step, line
        if status=="Ready":
            assert role not in initial and int(value)==start, line
            initial.add(role)
        else:
            assert status=="Input received" and loads==set(starts), line
            events.append((role,int(value)))
    if m := re.search(r"html_(alpha|beta)\] native loaded (alpha|beta)",line):
        child,role = m.groups()
        assert child==role and role in initial and role not in loads, line
        loads.add(role)
    if m := re.search(r"html_(alpha|beta)\] native closing (alpha|beta)",line):
        child,role = m.groups()
        assert child==role and role not in closed and role in loads, line
        print("Last PD samples before",role,"close")
        for name in sorted({"html_"+s for s in starts if s not in closed} | {"depot_rom"}):
            used,caps = samples[name]
            assert used>0 and caps>0
            print(f"  {name} {used} bytes ({used/2**20:.2f} MiB) {caps} caps")
        closed.add(role)
    if m := re.search(r'runtime\] child "html_(alpha|beta)" exited with exit value (-?\d+)',line):
        role,code = m.groups()
        assert role in closed and code=="0" and role not in exited, line
        exited.add(role)
        events.append((role,"exit"))

assert loads == closed == exited == set(starts), (loads, closed, exited)
first = events[0][0]
other = next(role for role in starts if role!=first)
def result(role,times):
    start,step = starts[role]
    return role,start+times*step

assert events==[result(first,1),result(other,1),(first,"exit"),result(other,2),(other,"exit")],events
print("Verified guest event order",events)
# Use the original geometry, metrics and focus/close checks against the new captures.
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("frames",previous/"scripts/04-check-frames.py")
frames = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frames)
frames.root = args.frames
frames.check(args.kernel)
changed = [frames.differences(args.kernel,1,2,x) for x in (24,536)]
assert bool(changed[0]) == (first=="alpha"), changed

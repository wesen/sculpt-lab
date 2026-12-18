"""Read a complete seL4 log for 90 Beta submissions, close, Alpha submission, close."""
import re
import sys
from pathlib import Path

initial = {}
latest = {}
samples = {"alpha": [], "beta": []}
events = []
collect = False
for line in Path(sys.argv[1]).read_text(errors="replace").splitlines():
    if re.search(r"illegal (READ|WRITE)|_Fault_UserException|exception .*pager_object", line):
        raise ValueError(line)
    if match := re.search(r"manager\] duo html_(alpha|beta) bytes=(\d+) caps=(\d+)", line):
        name, size, caps = match.groups()
        latest[name] = (int(size), int(caps))
        if collect:
            samples[name].append(latest[name])
    if match := re.search(r"html_(alpha|beta)\] native (alpha|beta) count=(\d+) amount=(\d+) status=(.*)", line):
        child, role, count, step, status = match.groups()
        assert child == role and int(step) == {"alpha": 1, "beta": 10}[role], line
        if status == "Ready":
            initial[role] = int(count)
        else:
            assert status == "Input received", line
            if not events:
                collect = True
                for name in samples:
                    samples[name].append(latest[name])
            events.append((role, int(count)))
    if "native closing beta" in line:
        collect = False
    if match := re.search(r'runtime\] child "html_(alpha|beta)" exited with exit value (-?\d+)', line):
        role, code = match.groups()
        assert code == "0", line
        events.append((role, "exit"))

assert initial == {"alpha": 41, "beta": 100}, initial
expected = [("beta", n) for n in range(110, 1001, 10)]
assert events == expected + [("beta", "exit"), ("alpha", 42), ("alpha", "exit")], events
print("Verified 90 Beta additions from 100 to 1000, Beta exit, Alpha 42, Alpha exit.")
for name, records in samples.items():
    sizes, caps = zip(*records)
    print(name, len(records), "PD samples from immediately before first input to before Beta exit")
    print("  bytes first/last/min/max", sizes[0], sizes[-1], min(sizes), max(sizes))
    print("  caps  first/last/min/max", caps[0], caps[-1], min(caps), max(caps))

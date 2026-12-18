"""Recalculate the tables from the checked trace, without reading a live VM."""
import csv
import hashlib
from pathlib import Path
import re
import sys

evidence = Path(__file__).resolve().parents[1] / 'sources'
lines = (evidence / 'serial-evidence.txt').read_text().splitlines()
sample = 0
writer = csv.writer(sys.stdout, lineterminator='\n')
writer.writerow(['run','sample','component','version','status','used_bytes','MiB','assigned_bytes','caps_used','caps_assigned'])
for line in lines:
    if line in ('second PASS', 'cold PASS'):
        run = line.split()[0]
        sample = 0
    elif 'panel] resources ' in line:
        sample += 1
        rows = re.findall(r'(\w+):(\d+):(\w+):(\d+)/(\d+):(\d+)/(\d+)', line)
        assert {r[0] for r in rows} == {'panel','js_store','js_monitor','js_notices','js_console'}
        for name, version, status, used, assigned, caps, quota in sorted(rows):
            writer.writerow([run,sample,name,version,status,used,int(used)/2**20,assigned,caps,quota])

# These identical unexpanded graphs were taken in three different executions.
files = [evidence/'screenshots'/(f+'.png') for f in ('first-exited','services-running','cold-graph')]
hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
assert len(hashes) == 1
print('Unexpanded graph digests match:', *hashes, file=sys.stderr)

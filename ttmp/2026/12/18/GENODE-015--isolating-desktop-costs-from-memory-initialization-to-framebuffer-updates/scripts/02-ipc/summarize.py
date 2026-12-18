"""Validate complete captures and report raw TSC intervals. No overhead subtraction."""
from statistics import median
import csv
from pathlib import Path
import sys
import json
import re

ticket = Path(__file__).resolve().parents[2]
logs = ticket/'sources/local/ipc'
out = ticket/'sources/02-ipc'
records = []
summary = []
for tag in sys.argv[1:]:
    for kind in ('ref','trial'):
        lines = (logs/f'ipc15-{tag}-{kind}.log').read_text().splitlines()
        assert lines.count('IPC15 DONE') == lines.count('IPC15 online cpus=2 cpu=0') == 1
        completed, batch = map(int, re.search(r'IPC15 completed=(\d+) batch=(\d+)', '\n'.join(lines)).groups())
        data = [tuple(map(int,line.split()[1:])) for line in lines if line.startswith('T15 ')]
        assert len(data) == 101 and completed == batch + len(data)*(batch+1)
        assert all(0 < a+b <= total and n > 0 and ticks > 0 for n,a,b,total,ticks in data)
        exits = json.loads(next(line[6:] for line in lines if line.startswith('EXITS ')))
        total_exits = sum(exits.values())
        assert len(exits) == 2 and min(exits.values()) >= 0
        phase = 'desktop' if 'IPC15 BenchmarkResetLog active' in lines else 'early'
        records.extend((tag,kind,phase,i,*row) for i,row in enumerate(data))
        n,a,b,t,batch_ticks = map(median,zip(*data))
        per = batch_ticks/batch
        measured = completed-batch
        summary.append((tag,kind,measured,batch,n,a,b,t,round(per,2),total_exits,round(total_exits/measured,5),phase))
        print(tag,kind,'call',a,'reply',b,'Nop',n,'batch ticks/pair',round(per,2),'exits per pair',round(total_exits/measured,5))
with (out/'samples.csv').open('w') as f:
    rows = csv.writer(f,lineterminator='\n')
    rows.writerow('pair,clock,phase,index,nop_ticks,call_ticks,reply_ticks,instrumented_pair_ticks,batch_ticks'.split(','))
    rows.writerows(records)
with (out/'runs.csv').open('w') as f:
    rows = csv.writer(f,lineterminator='\n')
    rows.writerow('pair,clock,roundtrips,batch_size,median_nop,median_call,median_reply,median_instrumented_pair,median_batch_per_pair,kvm_exits,kvm_exits_per_pair,phase'.split(','))
    rows.writerows(summary)
for phase in sorted({row[-1] for row in summary}):
    for i,label in enumerate(('NOP', 'call', 'reply', 'timed', 'batch', 'exits', 'exits_per_pair'),4):
        a,b = [median(row[i] for row in summary if row[1]==kind and row[-1]==phase)
               for kind in ('ref','trial')]
        print(phase, label, round(a,6), round(b,6), 'ratio',round(a/b,2) if b else None)

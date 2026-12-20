#!/usr/bin/env python3
"""Capture just the control records and aggregate page activity in the experiment."""
from pathlib import Path
import re,runpy,sys,json
here=Path(__file__).resolve().parent
read=runpy.run_path(str(here/'06-export.py'))['snapshot']
out=here.parent/'sources'
for run in sys.argv[1:]:
    db=read(run)
    clock,={int(r[0].split()[1]) for r in db.execute("SELECT line FROM events WHERE line LIKE 'TSC % kHz / APIC%'")}
    controls=[s.split('] ',1)[1] for s, in db.execute("""SELECT line FROM events WHERE component='relay_ui' AND
                 (line LIKE '%] TEST56 %' OR line LIKE '%] PAGER56 anonymous %' OR
                  line LIKE '%] PAGER56 cow %' OR line LIKE '%] PAGER56 bounds %') ORDER BY id""")]
    if run.startswith('paged56'):
        assert not controls
        counts={}
        end,=db.execute("SELECT max(id) FROM events").fetchone()
        last_checkpoint,=db.execute("SELECT max(end_us) FROM fleet_samples").fetchone()
        for eid,us,child,line in db.execute("""SELECT id,us,component,line FROM events WHERE line LIKE '%] PAGER56 %'"""):
            # A forced monitor quit can cut off the final serial line. Never
            # count a fragment or accept one inside the measurement interval.
            if eid==end and us>last_checkpoint and 'handler_ticks=' not in line:
                print("Unobserved terminal fragment", eid, line)
                continue
            assert re.search(r'pages=1009 reads=0 writes=0 bytes=0 handler_ticks=0$',line),line
            counts[child]=counts.get(child,0)+1
        # Atlas uses this ELF but has no Fleet heap timer. Its sole record
        # confirms installation, not access coverage. Report only Fleet windows.
        assert counts.pop('shell')==1
        assert len(counts)==6 and min(counts.values())>1
        print('Natural samples including install',counts)
        (out/(run+'-coverage.json')).write_text(json.dumps(counts,indent=2)+'\n')
        continue
    assert controls[-1]=='TEST56 PASS' and len(controls)==8
    grants=db.execute("SELECT count(*) FROM events WHERE line LIKE 'ZERO56 %'").fetchone()[0]
    assert (grants>0)==(run=='probe56')
    (out/(run+'-controls.txt')).write_text('tsc_khz='+str(clock)+'\n'+'\n'.join(controls)+'\n')
    for case in ('eager','lazy'):
        d={k:int(v) for line in controls if line.startswith('TEST56 '+case+' ')
           for k,v in re.findall(r'(\w+)=(\d+)',line)}
        print(run,case,'ms',*(round(d[f+'_ticks']/clock,6) for f in ['setup','edge','fill','repeat']))

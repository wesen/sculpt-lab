#!/usr/bin/env python3
"""Project matched lifetimes into two Tap tables, with the controls kept separate."""
from pathlib import Path
import json,re,runpy
here=Path(__file__).resolve().parent
out=here.parent/'sources'
check=runpy.run_path(str(here/'08-verify.py'))['check']
e,p=map(check,('eager56','paged56'))
rows=[]
def send(kind,**fields):
    rows.append(json.dumps(dict(run='tables56',type='paging.'+kind,data=fields),separators=(',',':')))

for stage in ('first','full','held','repeat'):
    assert e[stage].keys()==p[stage].keys()
    keys=e['full'] if stage=='first' else e[stage]
    for key in keys:
        a,b=e[stage][key],p[stage][key]
        send('match',stage=stage,child=a['child'].removesuffix('_ui'),epoch=a['epoch'],
             eager=a['pd'],paged=b['pd'],saved=a['pd']-b['pd'],touched=b['table_bytes'],
             eagerLive=a['live'],pagedLive=b['live'],eagerRW=a['rw'],pagedRW=b['rw'],
             eagerMs=a['clear_ms'],pagedMs=b['clear_ms'],eagerInit=a['frame_ms'],pagedInit=b['frame_ms'])
for run in ['probe56','quiet56']:
    lines=(out/(run+'-controls.txt')).read_text().splitlines()
    khz=int(lines[0].split('=')[1])
    for kind in ['eager','lazy']:
        d={k:int(v) for s in lines if s.startswith('TEST56 '+kind+' ')
           for k,v in re.findall(r'(\w+)=(\d+)',s)}
        send('cost',core=run,mode=kind,**{k:round(d[k+'_ticks']/khz,6) for k in ['setup','edge','fill','repeat']})
(out/'pairs.ndjson').write_text('\n'.join(rows)+'\n')
# Separate summary of both orders. Keep it independent of the control run.
boot=[]
for run in ['eager56','paged56','paged56r','eager56r']:
    phases=check(run)
    context,=[r['data'] for r in map(json.loads,(out/(run+'.ndjson')).read_text().splitlines()) if r['type']=='page.host']
    full=phases['full']
    first=[phases['first'][k] for k in full]
    data=dict(trial=run,charge=sum(r['pd'] for r in full.values()),
              firstCleared=sum(r['cleared'] for r in first),
              frontMs=round(sum(r['clear_ms'] for r in first),3),
              waitSeconds=context['runqueue_s'],minor=context['minor'],kvm=context['pf_taken'])
    boot.append(json.dumps(dict(run="recheck56",type="paging.boot",data=data),separators=(',',':')))
(out/'boots.ndjson').write_text('\n'.join(boot)+'\n')

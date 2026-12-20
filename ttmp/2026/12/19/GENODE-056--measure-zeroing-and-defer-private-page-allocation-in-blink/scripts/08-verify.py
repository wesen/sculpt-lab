#!/usr/bin/env python3
"""Offline check. Recompute each measured interval from the exported object lifetimes."""
import csv, json, sys
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'sources'

def check(trial):
    with (out/(trial+'-grants.csv')).open() as f:
        data=[{k:(v if k=='child' else int(v) if v else None) for k,v in row.items()}
              for row in csv.DictReader(f)]
    assert len({(r['child'],r['epoch'],r['object']) for r in data})==len(data)
    assert all(r['ticks']>0 and r['bytes']%4096==0 and (not r['end'] or r['end']>r['start']) for r in data)
    stages={}
    for line in (out/(trial+'.ndjson')).read_text().splitlines():
        rec=json.loads(line)
        assert rec['run']==trial
        if rec['type']!='page.window':continue
        row=rec['data']
        k=row['child'],row['epoch']
        stage=stages.setdefault(row['stage'],{})
        assert k not in stage
        made=[r for r in data if (r['child'],r['epoch'])==k and r['start']<row['event']]
        live=[r for r in made if not r['end'] or r['end']>row['event']]
        assert (len(made),len(live))==(row['grants'],row['objects'])
        assert sum(r['bytes'] for r in made)==row['cleared']
        assert sum(r['bytes'] for r in live)==row['live']
        assert sum(r['ticks'] for r in made)==row['ticks']
        assert round(row['ticks']/row['khz'],3)==row['clear_ms']
        assert row['has_pager']==int(not trial.startswith('eager56'))
        # Empirical regression values for these recordings, not a policy.
        expect=8192 if trial=='probe56' and row['child']=='relay_ui' else 0
        assert row['table_bytes']==expect
        seg,=[r for r in live if r['object']==6]
        assert seg['bytes']==(8855552 if trial.startswith('eager56') else 4739072)
        stage[k]={**row,'rw':seg['bytes'],'rw_ms':round(seg['ticks']/row['khz'],3)}
    first,full,held,repeat=(stages[x] for x in ('first','full','held','repeat'))
    assert len(first)==7 and len(full)==len(repeat)==6 and len(held)==5
    assert full.keys() | repeat.keys()==first.keys()
    assert full.keys() & repeat.keys()==held.keys()
    assert {a for a,e in full.keys() ^ repeat.keys()}=={'tasks_ui'}
    for name,g in stages.items():
        if name=='first': g={k:g[k] for k in full}
        print(trial,name,*(f"{field}={sum(r[field] for r in g.values())/unit:.3f}"
                          for field,unit in [('pd',2**20),('live',2**20),('cleared',2**20),
                                             ('clear_ms',1),('rw_ms',1),('table_bytes',1)]))
    return stages

if __name__=='__main__':
    for run in sys.argv[1:] or ['eager56','probe56','paged56','paged56r','eager56r']:
        check(run)

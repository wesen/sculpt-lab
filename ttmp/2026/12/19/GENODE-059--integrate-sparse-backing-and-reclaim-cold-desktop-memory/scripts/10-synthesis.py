#!/usr/bin/env python3
"""Reconcile the existing offline records against the original recorder databases.

Run after 06-export.py and 08-verify.py. Only numeric, component-local measurements
leave the read-only recorder. No guest or renderer build is required.
"""
from pathlib import Path
import json, re, sqlite3
from collections import Counter
root=Path(__file__).resolve().parents[1]
out=root/'sources'
dbs=next(root.parents[1].glob('17/GENODE-010--*/sources/local/serial'))
def events(ticket, file, kind):
    f=next(root.parent.glob(f'GENODE-0{ticket}--*/sources/{file}.ndjson'))
    return [x['data'] for x in map(json.loads,f.read_text().splitlines()) if x['type']==kind]
def stats(msg):
    return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',msg)}
def get(path):
    return sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
result={}
views=events(59,'owners','owner.view')
for trial in ('control59','fine59','data59','both59','purge59'):
    db=get(dbs/(trial+'.db'))
    rows={}
    for s in ('full','held','repeat'):
        rows[s]={k:dict(binary=b,epoch=e,pd=p,caps=c) for k,b,e,p,c in db.execute("""
            SELECT name,binary,epoch,used_bytes,used_caps FROM fleet_children
            JOIN fleet_samples ON sample=id WHERE label=?""",(s,))}
        assert len(rows[s])==(12 if s=='held' else 14)
        assert all(v['binary'] in ('js_service','blink_window') for v in rows[s].values())
        for r in views:
            if r['trial']==trial and r['stage']==s:
                d=rows[s][r['view']+'_ui']
                assert (d['pd'],d['caps'],d['epoch'])==(r['charge'],r['caps'],r['epoch'])
    full,held,repeat=rows.values()
    assert set(full)==set(repeat) and set(full)-set(held)=={'tasks','tasks_ui'}
    assert all(full[k]['epoch']==held[k]['epoch']==repeat[k]['epoch'] for k in held)
    pop={}
    for label,items in rows.items():
        pop[label]={}
        for b in ('js_service','blink_window'):
            selected=[v for v in items.values() if v['binary']==b]
            pop[label][b]={field:sum(x[field] for x in selected) for field in ('pd','caps')}
    def total(group):return sum(x['pd'] for x in group.values())
    stop=total(full)-total(held)
    pair=full['tasks']['pd']+full['tasks_ui']['pd']
    drift={k:held[k]['pd']-full[k]['pd'] for k in held}
    assert stop==pair-sum(drift.values())
    assert total(repeat)-total(held)==repeat['tasks']['pd']+repeat['tasks_ui']['pd']+sum(
        repeat[k]['pd']-held[k]['pd'] for k in held)
    caps={}
    for r in views:
        if r['trial']!=trial or r['stage']!='full':continue
        app=r['view']+'_ui'
        heap,=db.execute("select id from events where component=? and us=? and line like '%] JSHEAP %'",
                         (app,r['us'])).fetchone()
        phase,=db.execute("select line from events where component=? and id<? and line like '%] CAPACITY %' order by id desc limit 1",
                          (app,heap)).fetchone()
        z=stats(phase)
        assert z['ctl']==z['retain']==1 and z['pd']==r['pd']
        assert z['allocated']<=z['active']<=z['mapped']
        caps[app]={**z,'fleet_pd':r['charge'],'age_us':round(1000*r['ageMs'])}
    assert len(caps)==6
    result[trial]={'populations':pop,'stop':stop,'task_pair':pair,'survivor_change':drift,
                   'after_minus_full':total(repeat)-total(full),'capacity':caps}
    db.close()

for trial in ('purge59','manual59'):
    db=get(dbs/(trial+'.db'))
    notes={}
    for line, in db.execute("""select line from events where component='desktop_notes_ui'
           and line like '%] CAPACITY phase=%' order by id"""):
        phase=line.split('phase=')[1].split()[0]
        if phase in ['before','collect','purge']:
            assert phase not in notes
            notes[phase]=stats(line)
    assert len(notes)==3
    result.setdefault(trial,{})['notes']=notes
    db.close()
for name,trial in [('eager52',52),('sparse52',52),('release52',52),('buffer53',53),('direct53',53),
                   ('low53',53),('final53',53),('ctrl54',54),('slab54',54)]:
    r,=[r for r in events(trial,name,'code.desktop' if trial==52 else 'footprint.desktop') if r['checkpoint']=='full']
    result[name]={k:int(r[k]*(2**20 if trial==52 else 1)) for k in ('views','workers','fleet')}
    assert result[name]['views']+result[name]['workers']==result[name]['fleet']
native=events(55,'native55-backing','heap.native')
assert len(native)==6
result['native55']=dict(sum((Counter({k:v for k,v in r.items() if k!='child'}) for r in native),Counter()))
(out/'synthesis.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
for t in ('control59','fine59','data59','both59','purge59'):
    r=result[t]
    print(t,'pair, survivor delta, net stop, replacement delta (MiB)',
          [x/2**20 for x in [r['task_pair'],sum(r['survivor_change'].values()),r['stop'],r['after_minus_full']]])

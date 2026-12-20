#!/usr/bin/env python3
"""Reconcile compact evidence from GENODE-059. Only Python's standard library is needed."""
from pathlib import Path
import json,re
out=Path(__file__).resolve().parents[1]/'sources'
events=[json.loads(line) for line in (out/'owners.ndjson').read_text().splitlines()]
def rows(kind):
    return [e['data'] for e in events if e['type']=='owner.'+kind]
def verify():
    assert sum(x['count'] for x in rows('request'))==343
    assert all(x['tag']==255 and x['prot']==x['hint']==0 for x in rows('request'))
    trials=['control59','data59','fine59','both59','purge59']
    assert {e['trial'] for e in rows('host')}==set(trials+['request59'])
    for trial in trials:
        elf=(out/(trial+'-elf.txt')).read_text()
        assert 'tables 402653184 4132864' in elf
        for stage in ['first','full','held','repeat']:
            def matching(kind):return [r for r in rows(kind) if r['trial']==trial and r['stage']==stage]
            group,=matching('group')
            views=matching('view')
            assert len(views)==len({v['view'] for v in views})==(5 if stage=='held' else 6)
            assert [r['epoch'] for r in views if r['view']=='tasks']==dict(first=[4],full=[4],held=[],repeat=[9])[stage]
            for v in views:
                assert v['tables']==0 and v['mapped']<=v['backed']
                assert v['mapped']<=v['reserved'] and v['js']<=v['total']
                assert bool(v['backed'])==(trial in ['data59','both59'])
                assert v['pa']==v['chunks']*(524288 if trial in ['control59','data59'] else 131072)
            for key in group.keys()-{'trial','stage'}:
                if key=='caps' and stage=='first':continue
                assert sum(v[key] for v in views)==group[key],(trial,stage,key)
            if stage=='full':
                print(trial,group['charge']/1048576,'MiB',group['caps'],'caps',group['returned'],'returned data bytes')
    tests=(out/'checks.txt').read_text().splitlines()
    assert tests[-1]=='CHECK59 PASS'
    for round in range(2):
        measurements={r.split()[1]:{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',r)}
                      for r in tests[round*8:(round+1)*8]}
        for owner,size in [('code',262144),('data',65536),('pa',131072)]:
            live=measurements[owner+'_live']
            empty=measurements[owner+'_empty']
            assert live['backed']==size and empty['backed']==0
            assert live['caps']==empty['caps']+1 and live['pd']==empty['pd']+size
            assert empty['returned']==live['returned']+size
        assert measurements['start']['caps']==measurements['end']['caps']
    assert len(rows('pressure'))==7
    assert {r['epoch'] for r in rows('pressure')}=={2,3,4,6,7,8,9}
    for r in rows('pressure'):
        assert r['saved']==r['before']-r['afterPA']
        assert min(r['gcMs'],r['purgeMs'])>=0
    print('Verified all checkpoints, paired owner release tests and pressure calls.')
    manual=(out/'manual-keys.txt').read_text().splitlines()
    activity=(out/'profiler-keys.txt').read_text().splitlines()
    assert manual[-1]==activity[-1]=='PASS'
    for trace in [manual,activity]:
        assert all(any(line.startswith(label+' ') for line in trace) for label in ['key','pointer'])
    assert sum(line.startswith('PRESS59 gc_us=') for line in manual)==1
    assert [int(line.split('reset=')[1][0]) for line in activity if line.startswith('ADTIME ')]==[0,1,1]
    assert [line for line in activity if line.startswith('ADMODE ')][-2:]==[
        'ADMODE periodic=1 pulses=16','ADMODE periodic=0 pulses=16']
    print('Manual pressure and profiler keyboard controls passed.')
if __name__=='__main__':verify()

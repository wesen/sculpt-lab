#!/usr/bin/env python3
"""Verify the compact GENODE-057 evidence without VM disks, Slop or a compiler."""
import csv, json
from pathlib import Path
from statistics import median
root=Path(__file__).resolve().parents[1]/'sources'
events=[json.loads(line) for line in (root/'pages.ndjson').read_text().splitlines()]
def rows(kind):
    return [x['data'] for x in events if x['type']=='activity.'+kind]
assert len(rows('boot'))==5
for boot in rows('boot'):
    trial=boot['trial']
    data=[r for r in rows('sample') if r['trial']==trial]
    assert len(data)==boot['scans']
    if not data:
        assert trial in ('base57','off57','sparse57') and boot['output']==0
        continue
    assert len(data)==14 and len({(r['epoch'],r['passage']) for r in data})==14
    assert round(median(r['elapsed'] for r in data if not r['detail']),4)==boot['medianMs']
    for r in data:
        assert r['walk']<=r['elapsed'] and r['coarse']==0
        if r['view']!='relay':continue
        def read(suffix):
            with (root/(trial+'-'+suffix+'.csv')).open() as f:
                return [x for x in csv.DictReader(f) if int(x['sample'])==r['passage']]
        detail,anon=read('rows'),read('direct')
        assert len({x['base'] for x in detail})==len(detail)
        assert len({x['base'] for x in anon})==len(anon)
        for k,(suffix,key) in enumerate(zip('PAD',['present','accessed','dirty'])):
            assert sum(int(x,17) for d in detail for x in d['counts'][k::3])==r['all'+suffix]
            assert sum(int(x[key]) for x in anon)==r['anon'+suffix]
        if trial=='access57':
            tiles=[t for t in rows('tile') if t['mode']==r['mode']]
            assert len(tiles)==96
            codes={int(x['base']):x['counts'] for x in detail}
            for t in tiles:
                i=t['column']*3
                assert list(map(lambda x:int(x,17),codes[int(t['base'],16)][i:i+3]))==[t[k] for k in 'pad']
    print(trial,len(data),'scans, median summary ms',boot['medianMs'])
assert sorted((r['faults'],r['private']) for r in rows('dense'))==[(6,69632),(17,69632)]
lines=(root/'controls.txt').read_text().splitlines()
assert lines[-1]=='TEST56 PASS'
for label,n in [('aliases',0),('edges',8192),('reused',4096)]:
    assert sum(line.startswith('PAGER56 '+label+' ') and (' bytes='+str(n)+' ') in line for line in lines)==2
print('alias, release and dense controls verified')

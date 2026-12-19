#!/usr/bin/env python3
"""Verify process IDs independently of Studio JavaScript instance counters."""
import json,re
from pathlib import Path
logs=next(Path(__file__).resolve().parents[2].glob('GENODE-036--*/sources/local'))
def pair(name):
    data=json.loads((logs/(name+'.json')).read_text())
    rows=[l for l in data['report'].splitlines() if l.startswith('+ child dev_counter')]
    assert len(rows)==2
    for line in rows:print(name,line)
    return sorted(rows)
assert pair('inspect')==pair('reload')
for name in ('counter-before','counter-after'):
    pair(name)
for name in ('first','restore','final','desk36'):
    print('==',name,'==')
    data=(logs/(name+'.serial')).read_text(errors='replace')
    for line in data.splitlines():
        if re.search(r'Fleet (dev_counter |error (service.js|Invalid))|Studio view dev_counter |DESK mounted fleet/dev_counter ',line):print(line)
    if name in ('first','final'):
        assert 'instance=9 version=1 generation=1' in data
        assert 'instance=10 version=2 generation=3' in data
        assert 'Fleet dev_counter value '+('7' if name=='first' else '5') in data
    else:assert 'Studio view dev_counter instance=5 version=2 generation=0' in data

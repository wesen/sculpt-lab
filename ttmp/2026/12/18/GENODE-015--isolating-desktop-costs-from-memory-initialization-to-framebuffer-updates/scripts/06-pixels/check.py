#!/usr/bin/env python3
"""Validate both browser and deterministic remap probes. Convert guest TSC deltas to elapsed microseconds."""
import csv
from pathlib import Path
import re
import sys
from collections import defaultdict
from statistics import median
import hashlib
from PIL import Image

run=Path(sys.argv[1])
dest=Path(sys.argv[2])
log=(run/'serial.log').read_bytes().decode(errors='replace')
khz=int(re.search(r'TSC (\d+) kHz',log)[1])
data={}
modes={}
replay=defaultdict(list)
live=defaultdict(list)
active=None
counts=[0,0]
for line in log.splitlines():
    if '] PXL ' not in line:
        continue
    raw=line.split('] PXL ')[1]
    if raw.startswith('mode'):
        m=int(raw.split()[1])
        counts[m]+=1
        active=('full','rows')[m]+str(counts[m])
        modes[active]=m
        continue
    if raw=='replay done':
        continue
    index,case,*values=raw.split()
    m,check,h,row,writes,y,span,copy,refresh,errors=map(int,values)
    assert errors==0 and (h,row)==(932,4096),raw
    if not active:
        continue
    assert m==modes[active]
    assert 0<=writes<=span<=h
    assert (y==0 if span==0 else 60<=y and y+span<=60+h)
    # Count logical bytes. An unequal memcmp may consume only a prefix.
    reads=row*writes
    lower=reads+2*(h-writes)*row*check
    upper=reads+2*h*row*check
    item=dict(frame=index,mode=active,case=case,compared=check,writes=writes*row,
        read_min=lower,read_max=upper,refresh_calls=int(span>0),y=y,span=span,
        copy_us=round(copy*1000/khz,3),refresh_us=round(refresh*1000/khz,3),errors=errors)
    data[index]=item
    if case!='live':
        replay[active].append(item)

assert counts==[2,2],counts
for mode,samples in replay.items():
    assert [v['case'] for v in samples]==['remap','same','first','last','disjoint','scroll','all','restore']
    if mode.startswith('rows'):
        assert [v['writes']//4096 for v in samples[:5]]==[932,0,1,1,2]
        assert [v['span'] for v in samples[:5]]==[932,0,1,1,932]
        assert samples[3]['y']==991
        assert samples[6]['writes']==932*4096
    else:
        assert all(v['span']==932 and v['writes']==932*4096 for v in samples)
assert len(replay)==4
events=list(csv.DictReader((run/'events.csv').open()))
assert len(events)==24
for event in events:
    label=event['pass']
    k=event['key']
    path=run/f'{label}-{k}.png'
    with Image.open(path) as im:
        digest=hashlib.sha256(im.crop((32,114,1056,1046)).convert('RGB').tobytes()).hexdigest()
        assert event['rgb_sha256']==digest
    expected={'1':'(0, 0, 1024, 1)', '2':'(0, 931, 1024, 932)'}.get(k, '(0, 0, 1024, 932)')
    assert event['changed_bbox']==expected, event
    ids=event['serial_ids'].split()
    assert ids
    for i in ids:
        item=data[i]
        assert item['mode']==label and item['case']=='live'
        if modes[label] and k in ('1','2','3'):
            expected={'1':(4096,60,1),'2':(4096,991,1),'3':(8192,60,932)}[k]
            assert (item['writes'],item['y'],item['span'])==expected, item
        item['key']=k
        live[label].append(item)
for k in 'r12345':
    subset=[e for e in events if e['key']==k]
    assert len(subset)==4 and len(set(e['rgb_sha256'] for e in subset))==1,subset
for filename,rows in [('frames',list(data.values())),('events',events)]:
    with (dest/f'{filename}.csv').open('w',newline='') as out:
        columns=list(rows[0])
        if filename=='frames' and 'key' not in columns:
            columns.append('key')
        writer=csv.DictWriter(out,columns,lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
print('TSC kHz',khz,'verified frames',len(data),'settled page screenshots',len(events))
for label in modes:
    rows=live[label]
    ev=[e for e in events if e['pass']==label]
    print(label,'live frames',len(rows),'written',sum(v['writes'] for v in rows),
          'read range',sum(v['read_min'] for v in rows),sum(v['read_max'] for v in rows),
          'refresh calls',sum(v['refresh_calls'] for v in rows),
          'median first change ms',median(float(e['first_change_by_ms']) for e in ev),
          'aggregate QEMU CPU ms',sum(float(e['qemu_cpu_ms']) for e in ev))
for mode in ('full','rows'):
    timed=[row for row in events if row['pass'].startswith(mode)]
    measured=[v for label,items in live.items() if label.startswith(mode) for v in items]
    print('Combined',mode,'writes',sum(v['writes'] for v in measured),
        'read lower',sum(v['read_min'] for v in measured),'read upper',sum(v['read_max'] for v in measured),
        'calls',sum(v['refresh_calls'] for v in measured),'rows refreshed',sum(v['span'] for v in measured),
        'median observation ms',*[round(median(float(row[k]) for row in timed),3) for k in ('last_negative_ms','first_change_by_ms')],
        'QEMU cpu ms',sum(float(row['qemu_cpu_ms']) for row in timed))
    for pattern,keys in [('narrow','12'),('disjoint','3'),('scroll','4'),('full-colour','r5')]:
        relevant=[v for v in measured if v['key'] in keys]
        samples=[r for r in timed if r['key'] in keys]
        print(mode,pattern,'median callback us',round(median(v['copy_us']+v['refresh_us'] for v in relevant),3),
              'median refresh us',round(median(v['refresh_us'] for v in relevant),3),
              'median capture ms',*[round(median(float(row[k]) for row in samples),3) for k in ('last_negative_ms','first_change_by_ms')])
    for k in ('r','1','2','3','4','5'):
        rows=[item for key,items in live.items() if key.startswith(mode) for item in items if item['key']==k]
        print(mode,k,'callbacks',len(rows),'writes',sum(v['writes'] for v in rows),
              'spans',[v['span'] for v in rows],
              'copy+refresh us',[round(v['copy_us']+v['refresh_us']) for v in rows])

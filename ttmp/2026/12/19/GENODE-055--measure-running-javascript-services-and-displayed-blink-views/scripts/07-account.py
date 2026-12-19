#!/usr/bin/env python3
"""Reconcile native window charges using the same entrypoint's periodic counters."""
import json,re,sqlite3,sys,subprocess,runpy
from pathlib import Path
from collections import Counter

out=Path(__file__).resolve().parents[1]/'sources'
serial=next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))
owner=next(out.parent.parent.glob("GENODE-053--*/scripts/08-ownership.py"))
run='native55'
ledger=runpy.run_path(str(owner))['ledger']
rows=[]
# Only the executable and its direct loader dependencies, before VFS startup.
libs=[out/'local/native55.blink_window']
for pkg in ['expat','libc','vfs','libm','nss3','stdcxx']:
    directory='libc' if pkg=='libm' else pkg
    lib,=Path('depot/cproc/bin/x86_64').glob(directory+'/*/'+pkg+'.lib.so')
    libs.append(lib)
def writable(lib):
    headers=subprocess.check_output(['readelf','-lW',lib],text=True)
    size,=[int(x.split()[5],16) for x in headers.splitlines() if 'LOAD' in x and ' RW ' in x]
    return (size+4095)//4096*4096
segments=list(map(writable,libs))
with sqlite3.connect((serial/(run+'.db')).as_uri()+'?mode=rw',uri=True) as db:
    db.execute('BEGIN')
    grants=ledger(db)
    for line in (out/(run+'.ndjson')).read_text().splitlines():
        event=json.loads(line)
        d=event['data']
        if event['type']!='heap.live' or d['phase']!='window' or d['checkpoint']!='full':continue
        child=d['child']
        before=d['event_id']
        lines=[r[0].split('] ',1)[1] for r in db.execute(
          "SELECT line FROM events WHERE component=? AND id<? ORDER BY id DESC LIMIT 4",(child,before))]
        assert [s.split()[0] for s in lines]==['CAPACITY','ANON','PA','CODE_BACKED'],lines
        def fields(line):
            return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
        malloc,anon,pa=map(fields,lines[:3])
        assert malloc['ctl']==1 and malloc['retain']==1 and not anon['dropped']
        assert malloc['pd']==d['pd']
        geometry,=db.execute("""SELECT line FROM events WHERE component=? AND id<?
            AND line LIKE '%] blink starting %' ORDER BY id DESC LIMIT 1""",(child,before)).fetchone()
        width,height=map(int,geometry.split()[-1].split('x'))
        raster=(width*height*4+4095)//4096*4096
        live=[g for g in grants if g[:2]==[child,d['epoch']] and g[4]<before and (g[6] is None or g[6]>before)]
        assert [g[3] for g in live if 6<=g[2]<=14 and g[3] in segments]==segments
        assert raster in [g[3] for g in live]
        groups=dict(elf=sum(segments),raster=raster,partition=pa['backing_kib']*1024,code=int(lines[3].split()[1]),
                    anon=anon['bytes'],allocator=malloc['mapped']+malloc['reserved'])
        groups['remainder']=d['pd']-sum(groups.values())
        data=dict(child=child,pd=d['pd'],live=sum(g[3] for g in live),used=d['used'],allocated=malloc['allocated'],**groups)
        print(child,*(f'{k}={v/2**20:.2f}' for k,v in data.items() if k!='child'))
        rows.append(dict(type='heap.native',run=run,data=data))
assert len(rows)==6
total=Counter()
for r in rows:total.update({k:v for k,v in r['data'].items() if k!='child'})
print("Total MiB", {k:round(v/2**20,3) for k,v in total.items()})
(out/'native55-backing.ndjson').write_text("".join(json.dumps(r,separators=(",",":"))+"\n" for r in rows))

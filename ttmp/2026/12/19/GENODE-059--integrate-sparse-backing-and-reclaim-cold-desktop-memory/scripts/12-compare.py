#!/usr/bin/env python3
"""Export a controlled Fleet UI libc comparison from completed 049 recorder DBs."""
from pathlib import Path
import hashlib, json, re, sqlite3, subprocess
root=Path(__file__).resolve().parents[1]
out=root/'sources'
archive=next(root.parents[1].glob('17/GENODE-010--*/sources/local/serial'))
stage=out/'local/routing'
def digest(path):
    return subprocess.check_output(['sha256sum',path],text=True).split()[0]
def fields(line):
    return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
def elf(name):
    lib=stage/name
    lines=subprocess.check_output(['readelf','-lW',lib],text=True).splitlines()
    row,=[x.split() for x in lines if x.strip().startswith('LOAD ') and ' RW ' in x]
    sym=subprocess.check_output(['readelf','--dyn-syms','-W',lib],text=True).splitlines()
    binding,=[x.split()[4] for x in sym if x.endswith(' malloc')]
    return dict(writable=int(row[5],16),alignment=int(row[-1],16),malloc=binding)
def read(trial,folder=archive):
    path=folder/(trial+'.db')
    assert not Path(str(path)+'-wal').exists(),trial
    db=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
    db.row_factory=sqlite3.Row
    q=db.execute
    launches=[dict(x) for x in q("""select app,epoch,frame_us,worker_us from fleet_launch
                        where frame_us is not null order by epoch""")]
    assert len(launches)==7 and launches[-1]['app']=='tasks'
    assert q("select count(*) from events where line like '%] ADTIME %'").fetchone()[0]==0
    actions={k:[lo-t,end-t] for k,t,end,lo in q(
        "select * from fleet_actions where label in ('key','pointer')")}
    assert len(actions)==2
    points={}
    for label in ('full','held','repeat'):
        sample,=q('select * from fleet_samples where label=?',(label,))
        rows={}
        for name,b,e,p,c in q("""select name,binary,epoch,used_bytes,used_caps
            from fleet_children where sample=? order by name""",(sample['id'],)):
            assert name not in rows and b in ('js_service','blink_window')
            rows[name]=dict(epoch=e,binary=b,pd=p,caps=c)
            if b!='blink_window': continue
            h=q("""select * from fleet_heap_ready where child=? and epoch=? and phase='window'
                 and us<=? order by event_id desc limit 1""",(name,e,sample['begin_us'])).fetchone()
            assert h and h['used']<=h['total'] and h['app']+'_ui'==name
            def last(prefix):
                return q("""select line from events where component=? and id<? and line like ?
                         order by id desc limit 1""",(name,h['event_id'],'%] '+prefix+' %')).fetchone()[0]
            cap=fields(last('CAPACITY'))
            assert cap['pd']==h['pd'] and cap['ctl']==int(trial.removeprefix('uu').startswith('jem'))
            jem=None
            if cap['ctl']:
                jem={k:cap[k] for k in ('allocated','active','mapped','reserved')}
            pa=fields(last('PA'))
            anon=fields(last('ANON'))
            tables=fields(last('PAGER56'))
            assert not anon['dropped'] and tables['pages']==1009 and not tables['bytes']
            assert pa['backing_kib']==128*pa['chunks']
            rows[name]['window']=dict(self_pd=h['pd'],age_us=sample['begin_us']-h['us'],
                    used=h['used'],total=h['total'],physical=h['physical'],external=h['external'],
                    pa=1024*pa['backing_kib'],anon=anon['bytes'],code=int(last('CODE_BACKED').split()[-1]),
                    jem=jem,tables=tables['bytes'])
        assert len(rows)==(12 if label=='held' else 14)
        points[label]=rows
    full,held,repeat=points.values()
    assert set(full)==set(repeat) and set(full)-set(held)=={'tasks','tasks_ui'}
    assert full['tasks_ui']['epoch']==4 and repeat['tasks_ui']['epoch']==9
    for k in held:assert full[k]['epoch']==held[k]['epoch']==repeat[k]['epoch']
    db.close()
    return dict(samples=points,actions_us=actions,launches=launches)
if __name__=="__main__":
    trials=['slab59a','jem59a','jem59b','slab59b']
    with (stage/'control.js').open() as f:control=f.read()
    line="        route('ROM | label: libc.lib.so','parent | label: worker_libc.lib.so')\n"
    assert control.replace('if(ui){\n','if(ui){\n'+line)==(stage/'view.js').read_text()
    assert digest(stage/'renderer')==digest(stage.parent/'fine59.blink_window')
    data=dict(order=trials,sha256={f:digest(stage/f) for f in
             ['control.js','view.js','slab.so','jem.so','renderer']},
             libc={k:elf(k+'.so') for k in ('jem','slab')},runs={t:read(t) for t in trials})
    assert data['libc']['slab']['malloc']=='WEAK' and data['libc']['jem']['malloc']=='GLOBAL'
    (out/'ui-libc.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')

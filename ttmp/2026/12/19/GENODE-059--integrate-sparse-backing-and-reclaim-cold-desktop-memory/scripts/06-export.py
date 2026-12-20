#!/usr/bin/env python3
"""Read the GENODE-010 SQLite recorder plus the Fleet checkpoint tables."""
import json, re, sqlite3, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

root=Path(__file__).resolve().parents[1]
out=root/'sources'
serial=next(root.parents[1].glob('17/GENODE-010--*/sources/local/serial'))
link=next(root.parent.glob('GENODE-056--*/scripts/04-link.py'))
trials=sys.argv[1:] or ['request59','control59','data59','fine59','both59','purge59']

def emit(kind,**data):
    print(json.dumps(dict(type='owner.'+kind,run='owners59',data=data),separators=(',',':')))

def record(trial):
    binary=out/'local'/(trial+'.blink_window')
    elf=subprocess.check_output([sys.executable,'-B',str(link),str(binary)],text=True)
    (out/(trial+'-elf.txt')).write_text(elf)
    c=sqlite3.connect('file:'+str(serial/(trial+'.db'))+'?mode=ro',uri=True)
    q=c.execute
    assert q("select count(*) from events where line like '%] ADTIME %'").fetchone()==(0,)
    assert q("select count(*) from fleet_actions where label in ('key','pointer')").fetchone()==(2,)
    launches={e:(app,t,frame) for app,e,t,frame in q(
        'select app,epoch,start_us,frame_us from fleet_launch where frame_us is not null order by epoch')}
    assert len(launches)==7 and list(launches.values())[-1][0]=='tasks'
    owners=Counter()
    checks=[]
    groups=defaultdict(dict)
    samples=defaultdict(list)
    for us,app,line in q("select us,component,line from events where component like '%_ui' or component='shell' order by id"):
        msg=line.split('] ',1)[-1]
        if msg.startswith('REQUEST59 '):
            owners[tuple(map(int,re.findall(r'=-?(\d+)',msg)))]+=1
            assert 'hint=0 prot=0 flags=4098 fd=-1 tag=255' in msg
        if msg.startswith('CHECK59 '): checks.append(msg)
        if app=='shell':continue
        epochs=[e for e,(name,t,_) in launches.items() if name+'_ui'==app and t<=us]
        if not epochs:continue
        e=max(epochs)
        g=groups[e]
        v={k:int(value) for k,value in re.findall(r'(\w+)=(\d+)',msg)}
        if msg.startswith('CODE_BACKED '):
            g.clear()
            g.update(code=int(msg.split()[1]),returned=0,mapped=0,reserved=0,backed=0,
                     frees=0,decommits=0,paReturned=0)
        elif msg.startswith('RET59 '):g.update(paReturned=v['pa'])
        elif msg.startswith('PA backing_kib='):g.update(pa=v['backing_kib']*1024,chunks=v['chunks'])
        elif msg.startswith('DATA59 '):g.update(v)
        elif msg.startswith('ANON '):
            assert not v['dropped']
            g.update(anon=v['bytes'])
        elif msg.startswith('PAGER56 ') and 'installed' not in msg:
            assert v['bytes']==0 and v['pages']==1009
            g.update(tables=v['bytes'])
        elif msg.startswith('JSHEAP '):
            assert {'pa','code','anon','tables'}<=g.keys(),(trial,app,g)
            assert v['used']<=v['total'] and g['mapped']<=g['backed']
            rec=dict(g,us=us,phase=msg.split()[1],pd=v['pd'],js=v['used'],physical=v['physical'],total=v['total'])
            samples[e].append(rec)
        elif msg.startswith('PRESS59 '):
            a,b,d=samples[e][-3:]
            assert [r['phase'] for r in [a,b,d]]==['before','collect','purge']
            emit('pressure',trial=trial,view=launches[e][0],epoch=e,before=a['pd'],afterGC=b['pd'],afterPA=d['pd'],
                 saved=a['pd']-d['pd'],jsBefore=a['js'],jsAfter=d['js'],paStart=a['pa'],paEnd=d['pa'],
                 anonBefore=a['anon'],anonEnd=d['anon'],gcMs=v['gc_us']/1000,purgeMs=v['purge_us']/1000)
    if trial=='request59':
        assert owners
        for (size,*_),n in sorted(owners.items()):emit('request',size=size,count=n,tag=255,prot=0,flags=4098,hint=0,fd=-1)
    if trial=='both59':
        assert checks[-1]=='CHECK59 PASS',checks
        (out/'checks.txt').write_text('\n'.join(checks)+'\n')
    if trial!='request59':
        for stage in ['first','full','held','repeat']:
            rows=[]
            if stage=='first':
                for e in list(launches)[:-1]:
                    r,=[s for s in samples[e] if s['phase']=='presented']
                    rows.append((e,r,r['pd'],None))
            else:
                t,=q('select begin_us from fleet_samples where label=?',(stage,)).fetchone()
                for e,pd,caps in q("""select epoch,used_bytes,used_caps from fleet_samples join fleet_children
                    on sample=id where binary='blink_window' and label=? order by epoch""",(stage,)):
                    r=[s for s in samples[e] if s['us']<=t][-1]
                    rows.append((e,r,pd,caps))
            assert len(rows)==(5 if stage=='held' else 6)
            assert (max(launches) in {e for e,*_ in rows})==(stage=='repeat')
            for e,r,pd,caps in rows:
                view,start,frame=launches[e]
                emit('view',trial=trial,stage=stage,view=view,epoch=e,charge=pd,caps=caps,
                     frameMs=frame/1000,ageMs=0 if stage=='first' else (t-r['us'])/1000,**r)
            def total(k):return sum(r[k] for _,r,_,_ in rows)
            emit('group',trial=trial,stage=stage,charge=sum(p for _,_,p,_ in rows),
                 caps=None if stage=='first' else sum(n for _,_,_,n in rows),
                 **{k:total(k) for k in ['pa','chunks','code','anon','backed','reserved','mapped','returned','frees','decommits','js','physical','total','paReturned']})
    a,b=q("select begin_us,end_us from fleet_actions where label='idle_monitor'").fetchone()
    def host(t):
        return q('select us,user_s+system_s+guest_s,runqueue_s from host where us<=? order by us desc limit 1',(t,)).fetchone()
    h0,h1=host(a),host(b)
    emit('host',trial=trial,wall=round((h1[0]-h0[0])/1e6,3),cpu=round(h1[1]-h0[1],3),
         wait=round(h1[2]-h0[2],3),frameMs=sum(f for _,_,f in list(launches.values())[:-1])/1000)
    c.close()

for name in trials:record(name)

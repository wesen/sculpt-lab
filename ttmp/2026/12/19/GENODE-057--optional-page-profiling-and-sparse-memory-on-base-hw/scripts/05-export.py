#!/usr/bin/env python3
"""Validate completed Fleet recordings. Keep summaries and lossless 64 KiB rows."""
from pathlib import Path
from statistics import median
import csv, json, re, sqlite3, sys

day=Path(__file__).resolve().parents[2]
out=Path(__file__).resolve().parents[1]/'sources'
recordings=next((day.parent/'17').glob('GENODE-010--*'))/'sources/local/serial'
page=4096
span=page*512
def emit(kind,**data):
    print(json.dumps(dict(type='activity.'+kind,run='pages57',data=data),separators=(',',':')))

def analyze(name):
    c=sqlite3.connect('file:'+str(recordings/(name+'.db'))+'?mode=ro',uri=True)
    q=c.execute
    khz=int(q("select line from events where line like 'TSC %' limit 1").fetchone()[0].split()[1])
    def ms(ticks):
        return round(int(ticks)/khz,4)
    frames={epoch:(app,us,frame) for app,epoch,us,frame in q(
        'select app,epoch,start_us,frame_us from fleet_launch where frame_us is not null order by epoch')}
    assert len(frames)==7 and list(frames.values())[-1][0]=='tasks'
    stages={}
    for label,n in [('full',6),('held',5),('repeat',6)]:
        rows=list(q("""select name,epoch,used_bytes,used_caps from fleet_children c
            join fleet_samples s on c.sample=s.id where s.label=? and binary='blink_window'""",(label,)))
        assert len(rows)==n and sum(r[0]=='tasks_ui' for r in rows)==(n==6)
        stages[label]={r[1]:r for r in rows}
    assert set(stages['repeat'])-set(stages['full'])=={max(frames)}
    assert q("select count(*) from fleet_actions where label in ('key','pointer')").fetchone()==(2,)
    a,b=q("select begin_us,end_us from fleet_actions where label='idle_monitor'").fetchone()
    def host(t):
        return q('select us,user_s+system_s+guest_s,runqueue_s from host where us<=? order by us desc limit 1',(t,)).fetchone()
    h0,h1=host(a),host(b)
    samples={}
    cells={}
    direct={}
    raster={}
    size=0
    for app,us,line in q("select component,us,line from events where line like '%] AD%' order by id"):
        body=line.split('] ',1)[1]
        if not body.startswith(('ADCOUNT ','ADTIME ','ADTEST ','ADANON ','ADMAP ','ADRANGE ')):continue
        size+=len((line+'\n').encode())
        if body.startswith('ADTEST'):
            assert re.fullmatch(r'ADTEST before=[01] read=3 write=7 third=[01] quiet=1 again=7',body),body
            continue
        event,idx,*rest=body.split()
        i=int(idx)
        epoch=max(e for e,(child,t,_) in frames.items() if child+'_ui'==app and t<=us)
        s=samples.setdefault((epoch,i),{})
        if event=='ADMAP':
            start,row=rest
            assert len(row)==96 and (i,int(start)) not in cells
            cells[i,int(start)]=row
        elif event=='ADANON':
            start,length,pc,leaf,counts=rest
            region=direct.setdefault((i,int(start),int(length),int(pc)),[0,0,0])
            for k,v in enumerate(counts.split('/')): region[k]+=int(v)
        elif event=='ADRANGE':
            raster[i]=tuple(map(int,rest[1:]))
        elif event=='ADTIME':
            t=dict(x.split('=') for x in rest)
            assert int(t['reset'])==(i==1)
            s.update(calls=int(t['calls']),walk=ms(t['walk']),elapsed=ms(t['elapsed']),coarse=int(t['coarse']),endUs=us)
        else:
            for value in rest:
                group,counts=value.split('=')
                p,r,w=map(int,counts.split('/'))
                assert r<=p and w<=p
                s.update({group+'P':p,group+'A':r,group+'D':w})
    if name in ('base57','off57','sparse57'):
        assert not size
    else:
        assert set(samples)=={(e,i) for e in frames for i in (1,2)},samples.keys()
        assert q("select count(*) from events where line like '%] ADTEST %'").fetchone()==(1,)
    for (e,i),s in samples.items():
        assert s['calls'] and s['allP'] and not s['coarse']
        emit('sample',trial=name,view=frames[e][0],epoch=e,passage=i,mode='startup' if i==1 else 'interval',
             **s,detail=int(frames[e][0]=='relay'))
    quiet=[s['elapsed'] for (e,i),s in samples.items() if frames[e][0]!='relay']
    emit('boot',trial=name,khz=khz,frames=sum(frame for _,_,frame in list(frames.values())[:6])/1000,
        wall=round((h1[0]-h0[0])/1e6,3),cpu=round(h1[1]-h0[1],3),wait=round(h1[2]-h0[2],3),
        output=size,scans=len(samples),medianMs=round(median(quiet),4) if quiet else 0,
        charge=sum(r[2] for r in stages['full'].values()),caps=sum(r[3] for r in stages['full'].values()))
    if cells:
        with (out/(name+'-rows.csv')).open('w') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(('sample','base','counts'))
            for (i,start),row in sorted(cells.items()):w.writerow([i,start,row])
        with (out/(name+'-direct.csv')).open('w') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(('sample','base','bytes','return_pc','present','accessed','dirty'))
            for k,v in sorted(direct.items()):w.writerow([*k,*v])
        for i in (1,2):
            s=samples[min(frames),i]
            for k,suffix in enumerate('PAD'):
                assert sum(int(x,17) for (j,_),row in cells.items() if i==j for x in row[k::3])==s['all'+suffix]
                assert sum(r[k] for (j,*_),r in direct.items() if i==j)==s['anon'+suffix]
            lo,length=raster[i]
            regs=[(n,p,r) for (j,start,n,p),r in direct.items() if i==j]
            assert len({p for n,p,r in regs})==1
            emit('site',trial=name,passage=i,pc=hex(regs[0][1]),ranges=len(regs),
                 extent=sum(n for n,p,r in regs),present=s['anonP']*page,accessed=s['anonA']*page,
                 dirty=s['anonD']*page,frameStart=hex(lo),frameLength=length)
            if name=='access57':
                for (j,start),row in sorted(cells.items()):
                    if i!=j or start>=lo+length or start+span<=lo:continue
                    for col in range(32):
                        p,a,d=map(lambda x:int(x,17),row[col*3:col*3+3])
                        emit('tile',mode='startup' if i==1 else 'interval',base=hex(start),column=col,p=p,a=a,d=d)
    if name=='sparse57':
        assert q("select count(*) from events where line like '%] TEST56 PASS'").fetchone()==(1,)
        lines=[l.split('] ',1)[1] for l, in q("select line from events where component='relay_ui' and (line like '%] PAGER56 %' or line like '%] TEST56 %' or line like '%] DENSE57 %') order by id")]
        lines=lines[:lines.index('TEST56 PASS')+1]
        (out/'controls.txt').write_text('\n'.join(lines)+'\n')
        for line in lines:
            if line.startswith('PAGER56 '):
                _,kind,*rest=line.split()
                row={k:int(v) for k,v in (x.split('=') for x in rest)}
            if line.startswith('DENSE57 '):
                _,kind,p,t=line.split()
                emit('dense',policy=kind,faults=row['writes'],private=row['bytes'],
                     populate=ms(p.split('=')[1]),reread=ms(t.split('=')[1]))
    c.close()
for trial in sys.argv[1:] or ['base57','off57','access57','skip57','sparse57']:
    analyze(trial)

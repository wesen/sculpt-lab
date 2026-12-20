#!/usr/bin/env python3
"""Reconstruct clears, backing and first faults from the serial recorder."""
from collections import defaultdict
from pathlib import Path
import csv, json, re, runpy, sqlite3, sys

root = Path(__file__).resolve().parents[1]
out = root / "sources"
serial = next(root.parents[1].glob('17/GENODE-010--*/sources/local/serial'))
ledger = runpy.run_path(str(next(root.parent.glob('GENODE-053--*/scripts/08-ownership.py'))))['ledger']

def snapshot(name):
    assert name.isalnum()
    db = sqlite3.connect(':memory:')
    with sqlite3.connect((serial/(name+'.db')).as_uri()+'?mode=ro', uri=True) as source:
        source.backup(db)
    return db

def inspect(db, name):
    clocks = {int(line.split()[1]) for line, in db.execute("SELECT line FROM events WHERE line LIKE 'TSC % kHz / APIC%'")}
    assert len(clocks)==1
    khz, = clocks
    # The factory prints both records after timing. Pair by lifetime and
    # allocation ID, allowing arbitrary interleaving with other clients.
    timers = {}
    gen = defaultdict(int)
    for event, line in db.execute("SELECT id,line FROM events WHERE line LIKE 'ZERO56 %' OR line LIKE 'GRANT %' ORDER BY id"):
        words = line.split()
        child = words[1]
        if words[0]=='GRANT':
            if words[3]=='open': gen[child]+=1
            if words[3]=='alloc':
                key = child,gen[child],int(words[5])
                assert key not in timers
                timers[key] = [int(words[4]),event,None]
        else:
            record = timers[child,gen[child],int(words[2])]
            assert record[0]==int(words[3]) and record[2] is None
            record[2] = int(words[4])
    assert timers and all(t[2] is not None and t[2]>0 for t in timers.values())
    elapsed={event:ticks for size,event,ticks in timers.values()}
    objects=ledger(db)
    assert len(objects)==len(elapsed)
    db.row_factory=sqlite3.Row
    phases=[]
    for h in db.execute("""SELECT h.*,l.epoch,l.start_us,l.frame_us FROM fleet_heap h
      JOIN fleet_launch l ON h.child=l.app||'_ui' AND h.us>=l.start_us
      AND h.us<coalesce(l.retired_us,h.us+1) WHERE phase='presented' ORDER BY event_id"""):
        phases.append(('first',h))
    assert len(phases)==len({(r['child'],r['epoch']) for _,r in phases})==7
    for stage,idle in [('full','idle_monitor'),('held','idle_stopped'),('repeat','idle_repeat')]:
        rows=list(db.execute("""SELECT h.*,l.start_us,l.frame_us FROM fleet_heap_ready h
            JOIN fleet_launch l USING(app,epoch)
            JOIN fleet_children c ON c.name=h.child AND c.epoch=h.epoch
            JOIN fleet_samples s ON s.id=c.sample JOIN fleet_actions a
            WHERE s.label=? AND a.label=? AND h.phase='window'
            AND h.us BETWEEN a.begin_us AND s.begin_us
            ORDER BY h.event_id""",(stage,idle)))
        last = {row['child']:row for row in rows}
        assert len(last)==(5 if stage=='held' else 6)
        phases.extend((stage,h) for h in last.values())
    result=[]
    for stage,h in phases:
        child, epoch, event = h['child'], h['epoch'], h['event_id']
        grants=[g for g in objects if g[:2]==[child,epoch] and g[4]<event]
        live=[g for g in grants if g[6] is None or g[6]>event]
        assert live and all(g[4] in elapsed for g in grants)
        pages=db.execute("""SELECT line FROM events WHERE component=? AND id<? AND us>=?
                       AND line LIKE '%] PAGER56 %' ORDER BY id DESC LIMIT 1""",
                         (child,event,h['start_us'])).fetchone()
        touched=0
        if not name.startswith('eager56'):
            assert pages and ('] PAGER56 '+h['phase']+' ') in pages[0], (child,stage,pages)
            touched=int(re.search(r'bytes=(\d+)',pages[0])[1])
        else:
            assert not pages
        ticks=sum(elapsed[g[4]] for g in grants)
        counts = dict(trial=name,stage=stage,child=child,epoch=epoch,event=event,khz=khz,
                      grants=len(grants),objects=len(live),pd=h['pd'],used=h['used'],
                      cleared=sum(g[3] for g in grants),live=sum(g[3] for g in live),
                      ticks=ticks,clear_ms=round(ticks/khz,3),frame_ms=round(h['frame_us']/1000,3),
                      has_pager=int(bool(pages)),table_bytes=touched)
        result.append(counts)
    def host(us, order):
        direction,cmp=('DESC','<=') if order=='before' else ('ASC','>=')
        return db.execute(f'SELECT us,minflt,majflt,runqueue_s,rss FROM host WHERE us{cmp}? ORDER BY us {direction} LIMIT 1',(us,)).fetchone()
    start,stop=db.execute("""SELECT (SELECT min(start_us) FROM fleet_launch WHERE app='relay'),
            (SELECT begin_us FROM fleet_samples WHERE label='full')""").fetchone()
    a,b=host(start,'before'),host(stop,'after')
    def faults(t):
        return db.execute("SELECT cpu,pf_taken FROM kvm WHERE us=? ORDER BY cpu",(t,)).fetchall()
    ka,kb=db.execute("SELECT max(us) FILTER(WHERE us<=?), min(us) FILTER(WHERE us>=?) FROM kvm",(start,stop)).fetchone()
    first,last=dict(faults(ka)),dict(faults(kb))
    assert first and first.keys()==last.keys()
    context=dict(trial=name,kvm_start=ka,kvm_stop=kb,start=a['us'],stop=b['us'],minor=b['minflt']-a['minflt'],
                 major=b['majflt']-a['majflt'],runqueue_s=round(b['runqueue_s']-a['runqueue_s'],3),
                 rss_delta=b['rss']-a['rss'],pf_taken=sum(last.values())-sum(first.values()))
    return result,context,[(g,elapsed[g[4]]) for g in objects if g[0].endswith('_ui')]

def export(name):
    db=snapshot(name)
    rows,context,events=inspect(db,name)
    with (out/(name+'-grants.csv')).open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('child epoch object bytes start us end end_us ticks'.split())
        for g,ticks in events: w.writerow([*g,ticks])
    def emit(t,data):
        return json.dumps(dict(type='page.'+t,run=name,data=data),separators=(',',':'))+'\n'
    (out/(name+'.ndjson')).write_text(''.join(emit('window',row) for row in rows)+emit('host',context))
    for stage in ['first','full','held','repeat']:
        group=[r for r in rows if r['stage']==stage and (stage!='first' or (r['child'],r['epoch']) in
               [(x['child'],x['epoch']) for x in rows if x['stage']=='full'])]
        print(name,stage,len(group),*(round(sum(r[k] for r in group)/2**20,3)
              for k in ('pd','live','used','cleared','table_bytes')),round(sum(r['clear_ms'] for r in group),3))
    print(context)

if __name__=='__main__':
    for name in sys.argv[1:]:
        export(name)

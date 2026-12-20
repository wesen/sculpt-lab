#!/usr/bin/env python3
"""Audit both four-boot sets. Time is recorder-relative, except in guest paint fields."""
from pathlib import Path
from statistics import median
import json,runpy,sqlite3
tools=runpy.run_path(str(Path(__file__).with_name('12-compare.py')))
out=tools['out']
local=json.loads((out/'ui-libc.json').read_text())
remote=out/'local/uu'
timings={}
def timing(t,folder):
    db=sqlite3.connect((folder/(t+'.db')).as_uri()+'?mode=ro&immutable=1',uri=True)
    db.row_factory=sqlite3.Row
    q=db.execute
    assert q('pragma integrity_check').fetchone()[0]=='ok'
    checkpoint,=q("select begin_us from fleet_samples where label='full'").fetchone()
    rows=q("""select h.us,user_s+system_s+guest_s as cpu_s,runqueue_s,rss,pswpout,
             cpu_us,io_us,memory_us from host h join pressure p using(us)
             where h.us<=? order by h.us""",(checkpoint,)).fetchall()
    start,last=rows[0],rows[-1]
    parts={k:last[k]-start[k] for k in ('us','cpu_s','runqueue_s','pswpout','cpu_us','io_us','memory_us')}
    # Preserve the sampling offset. Do not assume this is the exact RSS at inspection.
    parts.update(samples=len(rows),age_us=checkpoint-last['us'],rss=last['rss'])
    frames=[dict(x) for x in q("""select app,epoch,raster_us,publish_us
                      from fleet_events where kind='present' and frame=1 order by epoch""")]
    warnings={k:q('select count(*) from events where line like ?',('%'+pattern+'%',)).fetchone()[0]
              for k,pattern in {'munmap':'munmap: failed to lookup','madvise':'madvise called, not implemented'}.items()}
    db.close()
    return dict(host=parts,frames=frames,warnings=warnings)
orders={'local':local['order'],'uu':['uuslab59d','uujem59d','uujem59b','uuslab59b']}
for machine,order in orders.items():
    for t in order:
        folder=remote if machine=='uu' else tools['archive']
        d=tools['read'](t,folder)
        if machine=='local':assert local['runs'][t]==d
        stats=timing(t,folder)
        assert [f['epoch'] for f in stats['frames']]==[l['epoch'] for l in d['launches']]
        for f,l in zip(stats['frames'],d['launches']):
            assert f['app']==l['app']
            f.update(l)
        stats['actions_us']=d['actions_us']
        stats['stages']={}
        for key,rows in d['samples'].items():
            views={k:v for k,v in rows.items() if 'window' in v}
            workers=[v for k,v in rows.items() if k not in views]
            stats['stages'][key]=dict(views={k:v['pd'] for k,v in views.items()},
                pd=sum(v['pd'] for v in views.values()),caps=sum(v['caps'] for v in views.values()),
                used=sum(v['window']['used'] for v in views.values()),
                workers=sum(v['pd'] for v in workers),worker_caps=sum(v['caps'] for v in workers))
        timings[t]=stats
        h=stats['host']
        f=stats['frames'][:-1]
        print(t,'samples',h['samples'],'age',h['age_us'],'first frame med',median(x['frame_us'] for x in f),
              'host CPU pressure %',round(100*h['cpu_us']/h['us'],3),'runqueue',round(h['runqueue_s'],3))
for order in orders.values():
    for j,s in [(order[1],order[0]),(order[2],order[3])]:
        for checkpoint in ('full','held','repeat'):
            a,b=[timings[t]['stages'][checkpoint] for t in (j,s)]
            assert set(a['views'])==set(b['views'])
            print(j,s,checkpoint,(a['pd']-b['pd'])/2**20,'MiB',b['caps']-a['caps'],'more caps')
hashes={file:digest for digest,file in (line.split() for line in (out/'local/boot-images.sha256').read_text().splitlines())}
(out/'two-hosts.json').write_text(json.dumps(dict(order=orders,runs=timings,images=hashes),indent=2,sort_keys=True)+'\n')

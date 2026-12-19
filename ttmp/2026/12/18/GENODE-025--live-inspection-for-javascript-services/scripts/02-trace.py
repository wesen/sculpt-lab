"""Use the real HTTP service. Never save or print the synthetic test string."""
import json, time, http.client, sys
from uuid import uuid4
secret=uuid4().hex
def api(data,code=200):
    c=http.client.HTTPConnection('127.0.0.1',8080,timeout=5)
    c.request('POST','/api',json.dumps(data),{'Origin':'http://127.0.0.1:8080','Content-Type':'application/json'})
    r=c.getresponse()
    raw=r.read()
    c.close()
    assert r.status==code, r.status
    if data['op']=='inspect': assert secret.encode() not in raw
    return json.loads(raw)
def inspect():
    result=api(dict(op='inspect'))
    for e in result['recent']:
        assert set(e)<=set('id source op status queueUs appUs storageUs httpUs'.split())
        assert e['op'] in ('search','list','create','save','get','unknown')
        assert e['appUs']>=e['queueUs']>=0
        if e['op']!='unknown': assert e['storageUs']>=0
        if e['source']=='HTTP': assert e['httpUs']>=0
    return result
def total(r): return sum(r['totals'].values())
def observe(name):
    before=inspect()
    start=time.monotonic()
    # Three refresh intervals are enough to distinguish one from two polling views.
    time.sleep(3)
    after=inspect()
    print(name,'seconds',round(time.monotonic()-start,3),'commands',total(after)-total(before),
          'snapshots',after['inspections']-before['inspections'])
if __name__=='__main__':
    if sys.argv[1]=='reset':
        r=inspect()
        print('After restart',r['totals'],'first reader sample',r['inspections'])
        assert r['totals']['conflict']==0 and r['totals']['error']==0
        assert api(dict(op='list'))['total']>=1
        sys.exit()
    observe('Atlas editor only')
    base=inspect()
    for _ in range(base['depth']+1):api(dict(op='list'))
    first=api(dict(op='create',title='Telemetry',body=secret,folder='Lab'))
    second=api(dict(**first,op='save'))
    assert second['revision']==2
    assert api(dict(**first,op='save'),409)['error']=='conflict'
    assert api(dict(op='search',q=secret))['total']==1
    api(dict(op=secret),400)
    end=inspect()
    assert end['totals']['error']==base['totals']['error']+1
    assert end['totals']['conflict']==base['totals']['conflict']+1
    events=end['recent']
    assert len(events)==end['depth']
    assert [e['id'] for e in events]==list(range(total(end),total(end)-len(events),-1))
    assert [(e['op'],e['status']) for e in events if e['source']=='HTTP'][:5]==[
      ('unknown','error'),('search','ok'),('save','conflict'),('save','ok'),('create','ok')]
    print('History wrap, sequence, outcomes, private query and unknown operation passed.')
    print(json.dumps(end,indent=2))
    # Check serial without copying any document fields into the evidence.
    from pathlib import Path
    log=next(Path(__file__).resolve().parents[2].glob('GENODE-021--*/sources/local/'+sys.argv[1]+'.serial'))
    assert secret.encode() not in log.read_bytes()
    print('Synthetic marker absent from serial and inspection replies.')

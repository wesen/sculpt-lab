#!/usr/bin/env python3
"""Run from the source root. Boot a new overlay for initial and reuse it for recover."""
import argparse, json, re, subprocess, sys, time, shutil, tempfile
from pathlib import Path
from http.client import HTTPConnection

parser=argparse.ArgumentParser()
parser.add_argument('guest')
parser.add_argument('phase',choices=['initial','verify','recover','stage','status'])
args=parser.parse_args()
here=Path(__file__).resolve().parent
logs=here.parent/'sources/local'
serial=logs/(args.guest+'.serial')
sdk=Path('repos/gems/experiments/workspace/studio')
sys.path.insert(0,str(sdk.resolve()))
from deploy import build_package,exchange

socket=Path('../'+args.guest+'.operator')
def request(op,id=None,error=None,**fields):
    r,_=exchange(socket,dict(op=op,id=id,**fields))
    if error:
        assert r.get('error')==error,(op,id,r)
        return
    assert 'error' not in r,(op,id,r)
    return r

def call(id,method,value=None):
    return request('call',id,method=method,args=value)['value']

def data(id,method,value=None):
    return json.loads(call(id,method,value))

def wait(predicate):
    deadline=time.monotonic()+300 # existing GENODE-030 cold boot guard
    while time.monotonic()<deadline:
        result=predicate()
        if result:return result
        time.sleep(.25)
    raise RuntimeError('timed out: '+str(predicate))

def trace():
    return serial.read_text(errors='replace') if serial.exists() else ''

def ids(label=None):
    raw=request('inspect','tasks')['report']
    if label:(logs/(label+'.txt')).write_text(raw)
    return {name:int(n) for name,n in re.findall(r'\+ child (\w+)\s*\|[^\n]*?\bid: (\d+)',raw)}

def launch(name):
    print('starting',request('start',name))
    wait(lambda:any(a['id']==name and a['state']=='ready' for a in request('list')))
    if name in views:
        wait(lambda:'DESK mounted fleet/'+name+' id=' in trace() and 'Studio view '+name+' ' in trace())

def http(path='/'):
    c=HTTPConnection('127.0.0.1',8082,timeout=10)
    c.request('GET',path)
    r=c.getresponse()
    body=r.read()
    c.close()
    return r.status,json.loads(body)

def stage():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'tasks'
        shutil.copytree(sdk/'apps/tasks',path)
        manifest=path/'manifest.json'
        p=json.loads(manifest.read_text())
        p.update(version=2,network=True)
        manifest.write_text(json.dumps(p))
        request('stage',package=build_package(path,quiet=True),error='incompatible replacement')
        p['network']=False
        manifest.write_text(json.dumps(p))
        view=path/'view.tsx'
        view.write_text(view.read_text().replace('My tasks','Release checklist'))
        subprocess.run([sdk/'studio','--socket',socket,'stage',path],check=True)
    print('Rejected extra network grant, staged Tasks version 2')

order=['indexer','tasks','files','monitor','notebook','web','console']
views=set(order)-{'web','indexer'}
wait(lambda:'Fleet ready packages=' in trace())
phase=args.phase
if phase=='stage':
    stage()
    sys.exit()
if phase=='status':
    print(request('list'))
    print(ids())
    sys.exit()
if phase!='verify':
    prior=request('list')
    print('Catalog',prior)
    if phase=='initial':
        assert not prior
    else:
        assert {a['id'] for a in prior if a['state']=='stopped'}==set(order)
    for name in order:
        if phase=='initial':
            request('install',package=build_package(sdk/'apps'/name,quiet=True))
        launch(name)
    wait(lambda:len(ids())==12)
    print('Children',ids('boot-'+phase))

if phase=='initial':
    for title in ['Measure the guest','Review the search index','Deploy the new Tasks view']:
        call('tasks','add',title)
    call('tasks','toggle',1)
    save=lambda n,rev,body:call('notebook','save',json.dumps(dict(id=n,revision=rev,title='Field notes',body=body)))
    assert save(0,0,'At violet station')==1
    wait(lambda:data('notebook','search','violet'))
    print('Body-only hit',data('notebook','search','violet'))
    request('stop','indexer')
    wait(lambda:'indexer' not in ids())
    assert save(1,1,'The jasmine garden opens at noon.')==1
    assert data('notebook','summary')['pending']==1
    print('Saved while offline',data('notebook','read',1))
    wait(lambda:'Background deferred' in trace())
    launch('indexer')
    wait(lambda:data('notebook','summary')['pending']==0)
    assert not data('notebook','search','violet')
    assert data('notebook','search','jasmine')[0]['id']==1
    print('Pending revision indexed after restart, old term removed')
    stage()
    print('Pre-deploy IDs',ids('staged'))
elif phase=='verify':
    wait(lambda:re.search(r'Studio view tasks instance=\d+ version=2',trace()) and request('inspect','tasks')['version']==2)
    assert ids('activated')=={k:int(v) for k,v in re.findall(r'\+ child (\w+)\s*\|[^\n]*?\bid: (\d+)',(logs/'staged.txt').read_text())}
    print('Live deployment retained all child IDs')
else:
    assert request('inspect','tasks')['version']==2
    assert data('notebook','read',1)['body']=='The jasmine garden opens at noon.'
    assert data('notebook','search','jasmine')[0]['id']==1
    typed=data('notebook','read',2)
    assert typed['title']=='Garden journal' and typed['body']=='Winter light in the greenhouse'
    assert data('notebook','search','greenhouse')==[{'id':2,'title':'Garden journal'}]
    print('Recovered release, document, search and autosaved keyboard input',typed)

entries=data('files','list','/data')
print('Storage',entries)
assert {'app-indexer.db','app-tasks.db','app-notebook.db'}<={e['name'] for e in entries}
print('Mounts',data('files','list','/'))
request('call','files',method='list',args='/data/..',error='directory')
sample=data('monitor','sample')
assert len(re.findall(r'\+ child ',sample['report']))==12
profile=lambda s:next(a for a in s['apps'] if a['id']=='tasks')['profile']['completed']
before=profile(sample)
assert call('tasks','size')==3
after=profile(data('monitor','sample'))
assert after>before
print('Monitor observed calls',before,after)
status,summary=http()
print('HTTP',status,summary)
assert status==200 and summary['state']['tasks']=={'total':3,'done':1}
assert summary['state']['notebook']['total']>=1 and 'jasmine' not in json.dumps(summary)
assert http('/deploy')[0]==404
print('PASS',phase)

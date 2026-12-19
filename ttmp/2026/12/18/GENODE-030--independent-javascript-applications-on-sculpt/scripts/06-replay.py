#!/usr/bin/env python3
"""Exercise the whole fleet on a disposable overlay. Run from the Genode root."""
from pathlib import Path
import argparse, json, re, shutil, subprocess, tempfile, time
from http.client import HTTPConnection
parser=argparse.ArgumentParser()
parser.add_argument('guest')
parser.add_argument('mode',choices=('initial','recover'))
args=parser.parse_args()
here=Path(__file__).resolve().parent
out=here.parent/'sources/local'
serial=out/(args.guest+'.serial')
monitor=next(here.parents[2].glob('17/GENODE-006--*/scripts/04-monitor.py'))
sdk=Path('repos/gems/experiments/workspace/studio')
def cli(*cmd,error=None):
    child=subprocess.run([sdk/'studio','--socket','../'+args.guest+'.operator',*cmd],
                         capture_output=True,text=True)
    if not child.stdout: raise RuntimeError(child.stderr)
    result=json.loads(child.stdout)
    if error:
        assert child.returncode and result=={'error':error},(cmd,result)
    else:
        assert not child.returncode,(cmd,result)
    return result
def call(app,method,value=None):
    return cli('call',app,method,json.dumps(value))['value']
def wait(predicate):
    until=time.monotonic()+300 # Same cold-start guard as the Studio Atlas test.
    while time.monotonic()<until:
        result=predicate()
        if result:return result
        time.sleep(.25)
    raise RuntimeError('Timed out waiting for '+str(predicate))
def trace():
    return serial.read_text(errors='replace') if serial.exists() else ''
def mounted(id):
    return trace().count('DESK mounted fleet/'+id+' id=')
def ready():
    apps=cli('list')
    return len(apps)==3 and all(a['state']=='ready' for a in apps)
def shot(name,*actions):
    subprocess.run(['python3','-B',monitor,'--frames',out,args.guest,*actions,
                    'wait:1','shot:'+args.guest+'-'+name],check=True,stdout=subprocess.DEVNULL)
def report():
    return cli('inspect','tasks')['report']
def ids(raw):
    return {name:int(n) for name,n in re.findall(r'\+ child (\w+)\s*\|[^\n]*?\bid: (\d+)',raw)}
def capture(name):
    raw=report()
    print(name,ids(raw))
    (out/(args.guest+'-'+name+'.txt')).write_text(raw)
    return ids(raw)
def http():
    try:
        c=HTTPConnection('127.0.0.1',8082,timeout=3)
        c.request('GET','/')
        r=c.getresponse()
        assert r.status==200,r.status
        return json.loads(r.read())
    except OSError:return None
    finally:c.close()
wait(lambda:'Fleet ready packages=' in trace())
apps=['tasks','tally','reader']
prior=cli('list')
print('Catalog',prior)
if args.mode=='initial':
    assert not prior
    for id in apps:
        assert cli('install',sdk/'apps'/id)['state']=='stopped'
else:
    assert sorted(a['id'] for a in prior)==sorted(apps)
    assert all(a['state']=='stopped' for a in prior)
for id in apps:
    print('Launch',cli('start',id))
wait(ready)
wait(lambda:mounted('tasks') and mounted('tally'))
wait(lambda:'Studio view tally' in trace() and 'Studio view tasks' in trace())
wait(lambda:len(ids(report()))==5)
base=capture('initial')
assert set(base)=={'tasks','tasks_ui','tally','tally_ui','reader'}
if args.mode=='initial':
    for index,title in enumerate(['Review the resource report','Compare both window identities','Restart only the counter'],1):
        assert call('tasks','add',title)==index
    for n in range(1,4):assert call('tally','count')==n
    assert call('reader','read')==3
    assert cli('discover','reader')=={'tally.total':{'args':'null','result':'number'}}
    cli('call','reader','forbidden','null',error='grant')
    cli('call','tally','count','5',error='argument type')
    print('Allowed reader to call tally.total, denied tally.count and non-null count argument')
    print('Reader logs',cli('logs','reader'))
    print('Tally profile',cli('profile','tally'))
    response=wait(http)
    assert response['state']=={'total':3,'clicks':3},response
    print('HTTP',response)
    shot('pair','sendkey f12')
    with tempfile.TemporaryDirectory(dir=out) as temp:
        candidate=Path(temp)/'tally'
        shutil.copytree(sdk/'apps/tally',candidate)
        def edit(file,old,new):
            path=candidate/file
            data=path.read_text()
            assert old in data,old
            path.write_text(data.replace(old,new))
        edit('manifest.json','"version": 1','"version": 2')
        edit('manifest.json','"network": true','"network": false')
        cli('reload',candidate,error='incompatible replacement')
        edit('manifest.json','"network": false','"network": true')
        edit('service.ts','value=value+1','value=value+5')
        edit('view.tsx','Field observations','Survey observations')
        edit('view.tsx','Add observation','Add five observations')
        edit('style.css','#2c5e54','#614780')
        edit('header.html','Field journal','Live survey')
        start=time.monotonic()
        assert cli('reload',candidate)['version']==2
        wait(lambda:re.search(r'Studio view tally instance=\d+ version=2',trace()))
        print('Reload to native view log ms',round((time.monotonic()-start)*1000))
    assert call('tally','count')==8
    assert call('reader','read')==8
    assert capture('live')==base
    shot('live')
    print('Restart',cli('restart','tally'))
    assert call('tasks','size')==3
    wait(ready)
    wait(lambda:mounted('tally')==2 and len(ids(report()))==5)
    renewed=capture('restart')
    assert set(renewed)==set(base)
    for name in base:
        assert (base[name]!=renewed[name])==(name in ('tally','tally_ui'))
    response=wait(http)
    print('HTTP after restart',response)
    assert response['state']=={'total':8,'clicks':0}
    assert call('reader','read')==8
    cli('stop','tally')
    assert cli('discover','reader')=={}
    cli('call','reader','read','null',error='unknown export')
    wait(lambda:len(ids(report()))==3 and trace().count('DESK removed fleet/tally')>=2)
    remaining=capture('stopped')
    assert remaining=={k:base[k] for k in ('tasks','tasks_ui','reader')}
    assert call('tasks','size')==3
    shot('stopped')
    print('PASS initial')
else:
    assert call('tasks','size')==3
    assert call('reader','read')==8
    response=wait(http)
    print('HTTP after cold boot',response)
    assert response=={'id':'tally','version':2,'state':{'total':8,'clicks':0}}
    shot('cold','sendkey f12')
    print('PASS cold recovery')

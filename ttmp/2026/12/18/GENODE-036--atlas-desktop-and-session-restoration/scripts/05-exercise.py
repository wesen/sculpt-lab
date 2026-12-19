#!/usr/bin/env python3
"""Drive the real operator port from the Genode root, one phase at a time."""
import json,sys,time
from pathlib import Path
sdk=Path('repos/gems/experiments/workspace/studio')
sys.path.insert(0,str(sdk.resolve()))
from deploy import exchange,build_package
guest,phase=sys.argv[1:]
def ask(op,id=None,**kw):
    reply,_=exchange(Path('../'+guest+'.operator'),dict(op=op,id=id,**kw))
    if op!='list':print(op,id or kw.get('package',{}).get('id'),reply,flush=True)
    assert 'error' not in reply,(op,reply)
    return reply

def ready(*names):
    end=time.monotonic()+300 # GENODE-010 boot guard
    while time.monotonic()<end:
        data={p['id']:p for p in ask('list') if p['state']=='ready'}
        if all(k in data for k in names):
            print('ready', {id:p['epoch'] for id,p in data.items()},flush=True)
            return data
        time.sleep(.25)
    raise RuntimeError(ask('list'))

apps=['indexer','tasks','notebook','pulse','web','files','console','monitor']
if phase=='install':
    have={p['id'] for p in ask('list')}
    for id in apps:
        if id not in have:ask('stage' if id=='monitor' else 'install',package=build_package(sdk/'apps'/id,quiet=True))
    ask('start','web')
    ready(*apps[:5])
    for id in ('files','console'):
        ask('start',id)
        ready(id)
elif phase=='exit':
    old=ready('tasks')['tasks']
    ask('exit','tasks')
    end=time.monotonic()+30 # Studio transport timeout
    while time.monotonic()<end:
        data=ask('list')
        if any(p['id']=='tasks' and p['epoch']>old['epoch'] and p['state']=='ready' for p in data):break
        time.sleep(.25)
    else:raise RuntimeError(ask('logs','tasks'))
    ask('logs','tasks')
elif phase=='recover':
    ready(*apps,'dev_counter')
elif phase=='status':
    print(json.dumps(ask('list'),indent=2))
else:raise ValueError(phase)

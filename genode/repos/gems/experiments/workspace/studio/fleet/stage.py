#!/usr/bin/env python3
"""Assemble the fixed manager and the nested init package from the staged Studio depot."""
from pathlib import Path
import subprocess
import shutil
import sys
documents=Path(sys.argv[1]) if len(sys.argv)>1 else None
extensions=['../relay/system-manager','../relay/compute-manager'] if documents else []
lab=Path('depot/lab')
here=Path(__file__).resolve().parent
runtime=(here.parents[2]/'services/js/runtime.js').read_text()
def package(name,archives,header,files):
    pkg=lab/'pkg'/name/'local'
    pkg.mkdir(exist_ok=True,parents=True)
    (pkg/'archives').write_text('\n'.join(dict.fromkeys(archives+['lab/raw/'+name+'/local']))+'\n')
    (pkg/'runtime').write_text(header+'\n+ content\n'+''.join('  + rom '+f+'\n' for f in sorted(files))+'-\n')
    # Check our flat archive list like depot_query before producing a disk.
    roots=[Path('depot')/a.replace('/src/','/bin/x86_64/')
           for a in (pkg/'archives').read_text().splitlines()]
    for module in files:
        if not any((root/module).is_file() for root in roots):
            raise SystemExit(f'{name} missing ROM {module}')
    subprocess.run(['tool/hid','check',pkg/'runtime'],check=True)
    subprocess.run(['tool/depot/dependencies','lab/pkg/x86_64/'+name+'/local'],check=True,stdout=subprocess.DEVNULL)
def read(kind,name,file):
    return (lab/kind/name/'local'/file).read_text()
def modules(name):
    return {s.strip()[6:] for s in read('pkg',name,'runtime').splitlines() if s.strip().startswith('+ rom ')}
def archives(name):
    return [s for s in read('pkg',name,'archives').splitlines() if s!='lab/raw/'+name+'/local']
def program(*names):
    code='\n'.join((here/(name+'.js')).read_text() for name in names)
    if documents and 'manager' in names:
        code+='\nconst dashboardTemplate='+(documents/'dashboard.json').read_text()+'\n'
    script=runtime.replace('/* application */',code)
    subprocess.run(['node','--check'],input=script,text=True,check=True)
    return script
def raw(name,data):
    path=lab/'raw'/name/'local'
    path.mkdir(parents=True,exist_ok=True)
    for key,value in data.items():
        (path/key).write_text(value)
    return set(data)
raw('manager',{'role':'svc_manager','service.config':read('raw','js_svc_app','service.config'),
               'service.js':program('policy','manager',*extensions)})
package('manager',archives('js_svc_app'),read('pkg','js_svc_app','runtime').split('+ content')[0].rstrip()+'\n  + rom',modules('js_svc_app'))
assets=raw('fleet',{'worker.role':'svc_worker','web.role':'svc_web',
    'service.config':read('raw','js_svc_app','service.config'),
    'web.config':read('raw','js_svc_http','service.config'),
    'service.js':program('worker'),'notes.config':read('raw','notebook','notes.config'),
    'role':'studio','index.html':read('raw','notebook','index.html')})
if documents:
    for role in ('relay','desktop_notes','relay_preview'):
        assets.update(raw('fleet',{role+'.role':role,role+'.html':(documents/(role+'.html')).read_text()}))
# The loader still requests libc.lib.so. Only the worker route substitutes it.
worker_lib = lab/'raw/fleet/local/worker_libc.lib.so'
subprocess.run(['bash', here/'build-worker-libc.sh', worker_lib], check=True)
assets.add(worker_lib.name)
for source in (lab/'raw/notebook/local').iterdir():
    if source.name not in assets:
        shutil.copyfile(source,lab/'raw/fleet/local'/source.name)
        assets.add(source.name)
package('fleet',archives('notebook')+archives('js_svc_http')+['genodelabs/src/init/2026-10-26'],
'''runtime | ram: 5G | caps: 22528 | binary: init
+ requires
  + rom config
  + report state
  + report control
  + report call
  + gui
  + nic
  + rtc
  + rm''',assets|modules('notebook')|modules('js_svc_http')|{'init'})

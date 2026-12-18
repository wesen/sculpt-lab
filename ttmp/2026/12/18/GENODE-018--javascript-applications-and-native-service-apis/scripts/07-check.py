"""Check the shipped Notes routes, then verify the order of observed guest events."""
from pathlib import Path
import re,subprocess,sys
import xml.etree.ElementTree as ET

def routes(doc,writer):
    children={c.get('name'):c for c in doc.findall('child')}
    assert set(children)=={'notes_store','notes_bus',writer}
    policies=children['notes_bus'].findall('config/policy')
    assert [p.attrib for p in policies]==[
        {'label':'notes_store -> request','report':writer+' -> request'},
        {'label':writer+' -> state','report':'notes_store -> state'}]
    def grants(name):
        return [(r.tag,r.get('name'),r[0].get('name') or r[0].tag)
                for r in children[name].find('connect')]
    common=[('rtc',None,'system_clock'),('rm',None,'parent')]
    assert grants('notes_store')==common+[
        ('fs','recall','recall_fs'),('rom','request','notes_bus'),('report','state','notes_bus')]
    gui=[] if writer=='notes_probe' else [('gui',None,'wm')]
    assert grants(writer)==gui+common+[('report','request','notes_bus'),('rom','state','notes_bus')]

for profile,writer in [('notes','notes'),('notes-test','notes_probe')]:
    deploy='repos/gems/sculpt/deploy/'+profile
    doc=ET.fromstring(subprocess.check_output(['tool/hid','format','--output-xml',deploy]))
    routes(doc,writer)
    doc.find('child/config/policy').set('report','browser -> request')
    try: routes(doc,writer)
    except AssertionError: pass
    else: raise AssertionError('unexpected writer passed the audit')
    print(profile,'routes PASS, substituted browser writer rejected by configuration audit')

def events(path,expected):
    data=Path(path).read_text(errors='replace')
    pos=0
    for marker in expected:
        pos=data.index(marker,pos)+len(marker)
    return data

if len(sys.argv)>1:
    events(sys.argv[1],['notes test exit before','notes restarting notes_store version=1',
        'notes restore revision=0','notes test exit after','notes restarting notes_store version=2',
        'notes restore revision=1 seq=2','notes replay revision=1','notes conflict revision=1','NOTES PASS'])
    text=events(sys.argv[2],['notes restore revision=1','notes view revision=1',
        'committed bytes=','notes save revision=2','notes view revision=2','blink closing notes',
        'notes restarting notes version=1','notes attach revision=2','notes view revision=2'])
    assert text.count('standalone V8')==1 and text.count('notes save revision=')==1
    mounts=re.findall(r'DESK mounted notes id=(\d+)',text)
    assert len(mounts)>=2 and mounts[0]!=mounts[1]
    print('PASS headless faults and view recreation, mounted IDs',mounts)

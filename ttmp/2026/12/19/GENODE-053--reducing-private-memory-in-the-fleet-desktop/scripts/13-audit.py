#!/usr/bin/env python3
"""Read-only ELF checks, controls and matched rendering observations."""
from pathlib import Path
import subprocess, re, sys, sqlite3, json, hashlib, math
out=Path(__file__).resolve().parents[1]/"sources"
local=out/"local"
serial=next(out.parents[2].glob("17/GENODE-010--*/sources/local/serial"))
records=[]

def emit(kind,**data):
    records.append(dict(type="footprint."+kind,run="audit53",data=data))

def elf(binary,new):
    file=local/("final53."+binary) if new else Path("depot/lab/bin/x86_64")/binary/"local"/binary
    def read(mode):
        return subprocess.check_output(["readelf","-W",mode,file],text=True).splitlines()
    sections={}
    for line in read("-S"):
        match=re.match(r"\s*\[\s*\d+\]\s+(\.eh_frame|\.gcc_except_table)\s+\S+\s+(\w+)\s+\w+\s+(\w+)",line)
        if match:
            sections[match[1]]=(int(match[2],16),int(match[3],16))
    assert ".eh_frame" in sections
    headers=[l.split() for l in read("-l") if l.lstrip().startswith("LOAD ")]
    writable=sum(math.ceil(int(h[5],16)/4096)*4096 for h in headers if 'W' in h[6])
    for start,size in sections.values():
        match=[h for h in headers if int(h[2],16)<=start and start+size<=int(h[2],16)+int(h[5],16)]
        assert len(match)==1 and ('W' in match[0][6]) != new
    for line in read("-r"):
        if " R_X86_64_" in line:
            offset=int(line.split()[0],16)
            assert not any(start<=offset<start+size for start,size in sections.values())
    emit("elf",binary=binary,build="new" if new else "stock",writable=writable,
         unwind=sections[".eh_frame"][1],digest=hashlib.sha256(file.read_bytes()).hexdigest())
    return writable

for binary in ['js_service','blink_window']:
    a,b=elf(binary,False),elf(binary,True)
    print(binary,"writable before, after, reduction",a,b,a-b)

for name in ['native53','libc53']:
    line=next(l for l in (local/(name+".serial")).read_text(errors="replace").splitlines() if "ENTRYCTRL " in l)
    emit("control",slot="manager",control=name,**{k:int(v) for k,v in re.findall(r"(\w+)=(\d+)",line)})
for name in ['probe53','share53']:
    with sqlite3.connect((serial/(name+'.db')).as_uri()+'?mode=ro',uri=True) as db:
        for what in ["unwind","intl"]:
            ok,bad=db.execute("select sum(line like ?),sum(line like ?) from events",("%WORKTEST "+what+"=1","%WORKTEST "+what+"=0")).fetchone()
            print(name,what,ok,bad)
            if name=="share53": assert ok==10 and bad==0
        line=db.execute("select line from events where component='manager' and line like '%WORKMEM phase=entry %'").fetchone()[0]
        emit("control",slot="manager",control=name,**{("bytes" if k=="pd" else k):int(v) for k,v in re.findall(r"(pd|caps)=(\d+)",line)})

def frames(name):
    with sqlite3.connect((serial/(name+'.db')).as_uri()+'?mode=ro',uri=True) as db:
        return {(a,e,i):r for a,e,i,r in db.execute("""SELECT app,epoch,frame,dirty_rows
            FROM fleet_events WHERE kind='present' AND frame>1 AND epoch<=8""")}

# Match by application, instance and frame number. These are announced dirty
# rows. The framebuffer can be refreshed across a larger bounding rectangle.
left,right=frames("buffer53"),frames("low53")
for app in sorted({k[0] for k in left.keys() & right.keys()}):
    keys=[k for k in left.keys() & right.keys() if k[0]==app]
    emit("paint",app=app,frames=len(keys),buffered=sum(left[k] for k in keys),direct=sum(right[k] for k in keys))
print("matched frames, dirty rows, full rows",*[sum(e['data'][k] for e in records if e['type']=="footprint.paint") for k in ('frames','buffered','direct')])

for name in sys.argv[1:]:
    with sqlite3.connect((serial/(name+'.db')).as_uri()+'?mode=ro',uri=True) as db:
        for child,line in db.execute("SELECT component,line FROM events WHERE line LIKE '%CAPACITY phase=first %'"):
            assert child.endswith('_ui')
            vals={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
            assert vals["ctl"]==vals["retain"]==1
            if any(e['data'].get('window')==child for e in records): continue
            pa=db.execute("SELECT line FROM events WHERE component=? AND line LIKE '%PA backing_kib=%' ORDER BY id LIMIT 1",(child,)).fetchone()[0]
            emit("first",window=child,pool=int(re.search("backing_kib=([0-9]+)",pa)[1])*1024,**vals)
        assert sum(e["type"]=="footprint.first" for e in records)==6
(out/"audit53.ndjson").write_text("".join(json.dumps(e,separators=(",",":"))+"\n" for e in records))

from pathlib import Path
from collections import Counter,defaultdict
import statistics, shlex, sys

legacy=Path(sys.argv[1])
lab=Path(sys.argv[2])
def inputs(line):
    return line.partition("|")[0].split()[3:]
def collect(out):
    shell=(out/"obj/headless/headless_shell.ninja").read_text()
    link,=(l for l in shell.splitlines() if ": link " in l)
    direct=inputs(link)
    archives={}
    files={}
    for ninja in (out/"obj").rglob("*.ninja"):
        for line in ninja.read_text().splitlines():
            if not line.startswith("build "):
                continue
            if ": alink " in line:
                archives[line.split(" ",2)[1].removesuffix(":")]=inputs(line)
            if ": cxx " in line or ": cc " in line:
                tok=line.split(" ",4)
                files[tok[1].removesuffix(":")]=tok[3]
    complete={obj for name in direct for obj in archives.get(name,[name])}
    assert all(x.endswith('.o') for x in complete)
    return direct,archives,files,complete
old,archive,files,objects=collect(legacy)
print("legacy stock",len(old),"explicit",len(objects),"expanded",flush=True)
new,newarchive,newfiles,newobjects=collect(lab/"out")
print("new stock",len(new),"explicit",len(newobjects),"expanded",flush=True)
qtobjects={str(Path(p).relative_to(legacy)) for kind in ("objects","archives") for p in shlex.split((legacy/("QtWebEngineCore_"+kind+".rsp")).read_text())}
qtcompiled={obj for name in qtobjects for obj in archive.get(name,[name])}
existing={f for f in objects if (legacy/f).is_file()}
present=existing & qtcompiled
missing=objects-present
durations={}
for line in (legacy/".ninja_log").read_text().splitlines():
    t=line.split("\t")
    if len(t)>3 and t[0].isdigit():
        durations[t[3]]=(int(t[1])-int(t[0]))/1000
def report(name,paths):
    measured=[durations[p] for p in paths if p in durations]
    size=sum((legacy/p).stat().st_size for p in paths if (legacy/p).is_file())
    print(name,len(paths),"bytes",size,"times",len(measured),"sum seconds",round(sum(measured)), "median",round(statistics.median(measured),2) if measured else 0)
def group(p):
    return "/".join(p.split("/")[1:3])
report("stock Qt object set",qtcompiled)
report("legacy headless present",present)
report("missing",missing)
report("existing but unused",existing-qtcompiled)
for prefix in ("obj/content/browser/","obj/ui/ozone/","obj/components/policy/","obj/components/sync/","obj/headless/","obj/net/","obj/components/"):
    report(prefix, [x for x in present if x.startswith(prefix)])
print("legacy missing groups",Counter(group(p) for p in missing).most_common(40))
print("private matching output names (flags still incompatible)",len(newobjects & present))
print("private missing groups by filename",Counter(group(p) for p in newobjects-present).most_common(25))
print("legacy Ozone factory inputs",[p for p in present if "ozone" in p and ("qt" in p or "constructor_list" in p or "platform_list" in p)][:18])
print("legacy non-Chromium source inputs",[(x,files[x]) for x in present if x in files and "/chromium/" not in files[x] and not files[x].startswith("gen/")][:10])
for filename,data in (('legacy.missing',missing),('legacy.available',present),('legacy.link',old),('current.missing',newobjects-present)):
    (lab/filename).write_text(''.join(p+' '+files.get(p,'')+'\n' for p in sorted(data)))

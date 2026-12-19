#!/usr/bin/env python3
"""Build a temporary thin archive with tagged direct mmap imports. Run in build/blink/out."""
import sys
import shlex
import subprocess
from pathlib import Path

out = Path(sys.argv[1]).resolve()
archive = Path("obj/third_party/blink/genode/libdocument.a")
imports = set()
with (out/"nm.log").open("w") as log, subprocess.Popen(
        ["nm","-A","-u",archive],text=True,stdout=subprocess.PIPE,stderr=log) as symbols:
    for line in symbols.stdout:
        if line.rstrip().endswith(" U mmap"):
            imports.add(Path(line.split(":")[1]).resolve())
    if symbols.wait():
        raise ValueError("nm failed, inspect nm.log")
for line in (out/"nm.log").read_text().splitlines():
    if not line.endswith(": no symbols"):
        raise ValueError(line)
def half_range():
    # Compile only a private copy of the Gin translation unit. Keep the
    # prepared GN tree intact and replace this one member in the thin archive.
    source = Path("../tree/gin/isolate_holder.cc")
    original = "obj/gin/gin/isolate_holder.o"
    pattern = "base::SysInfo::AmountOfVirtualMemory());"
    body = source.read_text()
    assert body.count(pattern)==1
    alt = out/"isolate_holder.cc"
    alt.write_text(body.replace(pattern, pattern+"\n  params->constraints.set_code_range_size_in_bytes(32ULL << 20);"))
    line = subprocess.check_output(["ninja","-t","commands",original],text=True).splitlines()[-1]
    args = shlex.split(line)
    assert args[-4:]==["-c",str(source),"-o",original]
    obj = out/"isolate_holder.o"
    names = {str(source):str(alt), original:str(obj), original+".d":str(obj)+".d"}
    subprocess.run([names.get(x,x) for x in args],check=True)
    return obj

lines = None
if sys.argv[2]=="flame":
    lines = next(Path(__file__).resolve().parents[2].glob("GENODE-052--*/sources/local/lines"))
members = []
substituted = False
for line in subprocess.check_output(["ar","t",archive],text=True).splitlines():
    path = Path(line).resolve()
    if sys.argv[2]=="half" and path==Path("obj/gin/gin/isolate_holder.o").resolve():
        path=half_range()
        substituted=True
    original = path
    if lines:
        candidate = lines / original.relative_to(Path.cwd())
        if candidate.is_file():
            print("lines", line)
            path = candidate
    if original in imports:
        rel = original.relative_to(Path("obj").resolve())
        tag = {"v8":"v8", "base":"base", "skia":"skia"}.get(rel.parts[0],"other")
        if "partition_allocator" in rel.parts:
            tag = "pa"
        name = "probe_"+tag+"_mmap"
        copy = out / (str(len(members))+"-"+path.name)
        subprocess.run(["objcopy","--redefine-sym","mmap="+name,path,copy],check=True)
        print(tag, rel)
        path = copy
    members.append(str(path))
if sys.argv[2]=="half" and not substituted:
    raise ValueError("no Gin object found")
if not imports:
    raise ValueError("no mmap references found")
(out/"members").write_text("\n".join(members)+"\n")
subprocess.run(["ar","crsT",out/"libtagged.a","@"+str(out/"members")],check=True)

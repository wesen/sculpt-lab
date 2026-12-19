#!/usr/bin/env python3
"""Build the Genode document object with the recorded GN command."""
from pathlib import Path
import shlex, sys, subprocess
work = Path(sys.argv[1]).resolve()
doc = "../tree/third_party/blink/genode/document.cc"
target = "obj/third_party/blink/genode/document/document.o"
def compile_one(original, src, candidate):
    line = subprocess.check_output(["ninja","-t","commands",original],text=True).splitlines()[-1]
    args = shlex.split(line)
    assert args[-4:]==["-c",src,"-o",original]
    obj = work/Path(original).name
    names = {src:str(candidate),original:str(obj),original+".d":str(obj)+".d"}
    subprocess.run([args[0],"-DFLEET_HEAP","-iquote",str(Path("../../../repos/gems/experiments/services/include").resolve()),"-iquote",str(Path(src).parent)]+[names.get(x,x) for x in args[1:]],check=True)
    return obj
changes = {Path(target).resolve():compile_one(target, doc, Path(doc))}
archive = "obj/third_party/blink/genode/libdocument.a"
members = [Path(path).resolve() for path in subprocess.check_output(["ar","t",archive],text=True).splitlines()]
assert all(members.count(p)==1 for p in changes)
(work/"members").write_text("".join(str(changes.get(m,m))+"\n" for m in members))
subprocess.run(["ar","crsT",work/"libdocument.a","@"+str(work/"members")],check=True)

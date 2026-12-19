#!/usr/bin/env python3
"""Link the real GN command for Gin in a private thin archive with a trace hook."""
from pathlib import Path
import shlex, sys, subprocess
work = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
file = "gin/v8_platform_page_allocator.cc"
src = "../tree/"+file
original = "obj/gin/gin/v8_platform_page_allocator.o"
root = Path("../../..").resolve()
candidate = work/Path(src).name
vendor = root/"build/native-v8/chromium"/file
if mode == "control":
    body = vendor.read_text()
else:
    patch = root/"repos/gems/experiments/blink/patches"/(file+".patch")
    subprocess.run(["patch","--batch","--fuzz=0","-o",candidate,vendor,patch],check=True)
    body = candidate.read_text()
body = 'extern "C" void genode_code_trace(const char *, void *, unsigned long, unsigned long);\n'+body
# Record requests at the caller boundary before the PA/libc permission translation.
for fn, size, arg in [("Allocate","length","permissions"), ("SetPermissions","length","permissions"),
                      ("Recommit","length","permissions"),("Decommit","size","0"),
                      ("DiscardSystem","size","0"),("Free","length","0"),("Release","length","new_length")]:
    start = body.index("PageAllocator::"+fn+("" if fn=="SetPermissions" else "Pages")+"(")
    if fn=="Allocate":
        # Both implementations can return early. Wrap the whole function body.
        left = body.index("{",start)+1
        right = body.index("\n}",left)
        body = (body[:left]+'\n  auto allocate = [&]() -> void * {'+body[left:right]+
                '\n  };\n  void *result = allocate();\n  if (result && length == (64UL << 20)) {\n'
                '    genode_code_trace("reserve",result,length,permissions);\n'
                '    genode_code_trace("align",result,length,alignment);\n  }\n  return result;'+body[right:])
    elif mode=="control":
        left = body.index("{",start)+1
        body = body[:left]+f'\n  genode_code_trace("{fn}", address, {size}, {arg});'+body[left:]
if mode == "stress":
    body = 'extern "C" bool check_code_pages();\n'+body.replace(
        '  void *result = allocate();',
        '  if (length == (64UL << 20) && !check_code_pages()) return nullptr;\n  void *result = allocate();')
candidate.write_text(body)
def compile_one(original, src, candidate):
    line = subprocess.check_output(["ninja","-t","commands",original],text=True).splitlines()[-1]
    args = shlex.split(line)
    assert args[-4:]==["-c",src,"-o",original]
    obj = work/Path(original).name
    names = {src:str(candidate),original:str(obj),original+".d":str(obj)+".d"}
    subprocess.run([args[0],"-iquote",str(Path(src).parent)]+[names.get(x,x) for x in args[1:]],check=True)
    return obj
changes = {Path(original).resolve():compile_one(original, src, candidate)}
if mode == "stress":
    doc = "../tree/third_party/blink/genode/document.cc"
    target = "obj/third_party/blink/genode/document/document.o"
    script = Path(__file__).with_name("08-hot-js.inc").read_text()
    src_body = Path(doc).read_text()
    assert src_body.count("  blink_focus(1);")==1
    doc_copy = work/"document.cc"
    doc_copy.write_text(src_body.replace("  blink_focus(1);",script+"  blink_focus(1);"))
    changes[Path(target).resolve()] = compile_one(target,doc,doc_copy)
archive = "obj/third_party/blink/genode/libdocument.a"
members = [Path(path).resolve() for path in subprocess.check_output(["ar","t",archive],text=True).splitlines()]
assert all(members.count(p)==1 for p in changes)
(work/"members").write_text("".join(str(changes.get(m,m))+"\n" for m in members))
subprocess.run(["ar","crsT",work/"libdocument.a","@"+str(work/"members")],check=True)

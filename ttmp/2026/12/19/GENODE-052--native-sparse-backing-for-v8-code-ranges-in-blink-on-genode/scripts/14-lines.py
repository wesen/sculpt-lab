#!/usr/bin/env python3
"""Compile private objects with line tables. Run from build/blink/out."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess, shlex,sys
out = Path(__file__).resolve().parents[1]/"sources/local/lines"
out.mkdir(parents=True,exist_ok=True)
targets = ["gin/gin/v8_platform_page_allocator","base/base/base_jumbo_36",
           "base/base/base_jumbo_42",
           "third_party/blink/renderer/core/core_hot/core_hot_jumbo_2",
           "third_party/blink/renderer/core/core_hot/core_hot_jumbo_3",
           "third_party/blink/renderer/core/core/core_jumbo_58",
           "base/allocator/partition_allocator/src/partition_alloc/allocator_core/page_allocator",
           "skia/skia/SkOSFile_posix","third_party/freetype/freetype_source/ftsystem",
           "third_party/fontconfig/fontconfig/fccache",
           "v8/v8_libbase/platform-posix",
           *["v8/v8_base_without_compiler/v8_base_without_compiler_jumbo_"+str(i) for i in (19,25,58)]]
def compile_one(target):
    obj="obj/"+target+".o"
    copy=out/obj
    if copy.exists() and copy.stat().st_mtime>Path(obj).stat().st_mtime:
        return
    copy.parent.mkdir(parents=True,exist_ok=True)
    command = subprocess.check_output(["ninja","-t","commands",obj],text=True).splitlines()[-1]
    args = shlex.split(command)
    assert args[-2:]==["-o",obj],args[-4:]
    names = {obj:str(copy)+".tmp",obj+".d":str(copy)+".d"}
    subprocess.run([names.get(arg,arg) for arg in args]+["-g1"], check=True)
    tmp=Path(str(copy)+".tmp")
    assert ".debug_line" in subprocess.check_output(["readelf","-SW",tmp],text=True)
    tmp.replace(copy)
    print("lines",obj,flush=True)
if len(sys.argv)>1:
    compile_one(targets[0])
else:
    # Leave headroom for the guest and browser on the shared workstation.
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(compile_one,targets))

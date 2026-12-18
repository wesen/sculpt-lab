"""Compile a proposed platform patch in each graph's own compiler configuration."""
from pathlib import Path
import shlex
import subprocess
import sys

root = Path.cwd()
sparse = "--sparse" in sys.argv
work = root / "build/blink-link" / ("sparse" if sparse else "allocation")
work.mkdir(parents=True, exist_ok=True)
if sparse:
    pool = root / "repos/gems/experiments/blink/pool"
    alias = work / "genode_pool"
    if not alias.exists():
        alias.symlink_to(pool)
    assert alias.resolve() == pool
pa = "base/allocator/partition_allocator/src/partition_alloc"
target = f"obj/{pa}/allocator_core/page_allocator.o"
old = root / ("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/"
              "qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
new = root / "build/blink/out"
source = root / "build/native-v8/chromium" / pa
patched = work / "partition_alloc/page_allocator_internals_posix.h"
if "--probe" in sys.argv:
    snippet = work / "aligned.cc"
    snippet.write_text("""
#include <bit>
#include <sys/mman.h>
#include "partition_alloc/partition_address_space.h"
using namespace partition_alloc::internal;
static_assert(MAP_ALIGNED(std::countr_zero(PartitionAddressSpace::CorePoolsSize())) ==
              0x1d000000);
""")
else:
    patched.parent.mkdir(exist_ok=True)
    overlay = root / "repos/gems/experiments/blink/patches" / pa
    subprocess.run(["patch", "--batch", "--fuzz=0", "-o", patched,
                    source / patched.name, overlay / (patched.name+".patch")],check=True)

for build, stem in [(old, "earlier"), (new, "fresh")]:
    line = work / (stem + ".cmd")
    rule = build / "obj" / pa / "allocator_core.ninja"
    if not line.exists() or rule.stat().st_mtime > line.stat().st_mtime:
        line.write_text(subprocess.check_output(["ninja","-t","commands","-s",target],
                                               cwd=build, text=True))
    cmd = shlex.split(line.read_text())
    assert cmd[-2:] == ["-o",target] and cmd[-4] == "-c"
    flags = cmd[1:cmd.index("-MMD")] + cmd[cmd.index("-MF")+2:-4]
    out = work / (stem+".o")
    compile = [cmd[0],"-I"+str(work),*flags,"-O1","-g0"]
    if "--probe" in sys.argv:
        subprocess.run([*compile, "-fsyntax-only",snippet],cwd=build,check=True)
    else:
        subprocess.run([*compile, "-c",source / "page_allocator.cc", "-o",out],
                       cwd=build,check=True)
        if sparse:
            symbols = subprocess.check_output(["nm", "-u", out], text=True).split()
            for name in ("reserve", "release", "set", "zero"):
                assert "genode_pa_"+name in symbols, (stem, name)
    print("PASS",stem,flush=True)

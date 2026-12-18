#!/bin/bash
# Build the normal Genode kernel recipe against an isolated copy of the port.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
tools=$(realpath "$here"/../../../17/GENODE-009--*/scripts/09-selector-test/tools)
export PATH="$tools:$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin"
base=$(realpath "$here/../sources/local")
src=$base/sel4
if [[ ! -d $src ]]; then
    cp -a contrib/sel4-*/src/kernel/sel4 "$src"
fi
header=include/arch/x86/arch/benchmark.h
python3 - contrib/sel4-*/src/kernel/sel4/$header "$src/$header" <<'PY'
from pathlib import Path
import sys
original, dest = map(Path,sys.argv[1:])
s = original.read_text()
a, b = s.index("    asm volatile("), s.index("    return ((uint64_t)")
assert s[a:b].count("cpuid") == 2
dest.write_text(s[:a] + '''    /* Elapsed-time probe for the x86-64 KVM lab only. */
    asm volatile("lfence; rdtsc; lfence"
                 : "=a"(low), "=d"(high) : : "memory");

''' + s[b:])
PY
build=$base/clock
if [[ ! -f $build/Makefile ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$build"
fi
cp "$base/build/etc/build.conf" "$build/etc/build.conf"
make -C "$build" -j2 kernel/sel4 KERNEL=sel4 BOARD=pc SEL4_DIR="$src" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
lib=var/libcache/kernel-sel4-pc
grep -F "CMAKE_HOME_DIRECTORY:INTERNAL=$src" "$build/$lib/CMakeCache.txt"
cmp "$build/$lib/gen_config/kernel/gen_config.h" "$here"/../../GENODE-013--*/sources/local/core/$lib/gen_config/kernel/gen_config.h
sha256sum "$build/bin/sel4-pc"

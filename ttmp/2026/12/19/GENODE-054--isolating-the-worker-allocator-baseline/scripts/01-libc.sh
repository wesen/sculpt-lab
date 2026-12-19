#!/bin/bash
# Rebuild the same staged cproc source both ways in a private depot.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out="$here/../sources/local"
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin"
version=${1:?slab or jemalloc}
[[ $version == slab || $version == jemalloc ]]
src="$out/lab/src/libc/$version"
mkdir -p "$out/lab/src/libc"
if [[ ! -e "$out/lab/api" ]];then ln -s "$PWD/depot/cproc/api" "$out/lab/api";fi
if [[ ! -d $src ]];then
    cp -a depot/cproc/src/libc/2026-10-27-a "$src"
    if [[ $version == slab ]];then
        # Select the existing weak allocator and omit jemalloc's save/reset/clone hooks.
        sed -i 's/libc-libkern libc-jemalloc$/libc-libkern/' "$src/lib/mk/libc.mk"
        grep -q 'libc-libkern$' "$src/lib/mk/libc.mk"
        patch -d "$src" -p1 --fuzz=0 < "$here/worker.patch"
    fi
fi
make -j4 -f tool/depot/mk/build_bin_archive "libc/$version" \
    USER=lab SPEC=x86_64 DEPOT_DIR="$(realpath "$out")" KEEP_BUILD_DIR=1 \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
lib="$out/lab/bin/x86_64/libc/$version/libc.lib.so"
readelf -Ws "$lib" | grep -E ' (malloc|free|je_extents_rtree)$'
readelf -lW "$lib" |grep 'LOAD'
if nm -D -u "$lib" |grep -E '_jemalloc_(data|bss)';then exit 1;fi
sha256sum "$lib"

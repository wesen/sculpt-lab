#!/bin/bash
# Worker-only libc. Run from the prepared source root, like stage.py.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
source=depot/cproc/src/libc/2026-10-27-a
# The depot version names an immutable archive. Rebuild when our patch changes.
key=$(sha256sum "$here/worker.patch" "$0" | sha256sum | cut -d' ' -f1)
out="$PWD/build/fleet-libc/$key"
lib="$out/lab/bin/x86_64/libc/slab/libc.lib.so"
if [[ ! -f "$out/verified" || ! -s "$lib" ]];then
    mkdir -p "$out/lab/src/libc"
    if [[ ! -e "$out/lab/api" ]];then ln -s "$PWD/depot/cproc/api" "$out/lab/api";fi
    src="$out/lab/src/libc/slab"
    if [[ ! -d "$src" ]];then
        tmp=$(mktemp -d "$out/lab/src/libc/tmp.XXXXXXXX")
        cp -a "$source"/. "$tmp/"
        sed -i 's/libc-libkern libc-jemalloc$/libc-libkern/' "$tmp/lib/mk/libc.mk"
        grep -q 'libc-libkern$' "$tmp/lib/mk/libc.mk"
        patch --batch -d "$tmp" -p1 --fuzz=0 < "$here/worker.patch"
        mv "$tmp" "$src"
    fi
    make -j4 -f tool/depot/mk/build_bin_archive libc/slab \
        USER=lab SPEC=x86_64 DEPOT_DIR="$out" KEEP_BUILD_DIR=1 \
        CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
    nm -D "$lib" > "$out/symbols"
    grep -Eq ' W malloc$' "$out/symbols"
    if grep -Eq 'je_extents_rtree|_jemalloc_(data|bss)' "$out/symbols";then exit 1;fi
    touch "$out/verified"
fi
install -m 644 "$lib" "$1"

#!/bin/bash
# Recompile only the small C++ service against the same standalone V8 archive.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
src=$PWD/repos/gems/experiments/js_services
lib=build/native-v8/out/obj/v8
sha256sum "$lib/v8_libbase/platform-posix.o"
"${cross}ar" p "$lib/libv8_monolith.a" platform-posix.o |cmp - "$lib/v8_libbase/platform-posix.o"
"${cross}objdump" -dr --disassemble=mprotect "$lib/v8_libbase/platform-posix.o" |
    awk '/<mprotect>:/ {capture=1} capture && /genode_cache_coherent/ {print; found=1} END {if(!found) exit 1}'
for opt in O2 O3; do
    depot=$(realpath "$here/../sources/local")/service-$opt
    mkdir -p "$depot/lab/src/js_service"
    if [[ ! -e $depot/lab/api ]]; then
        ln -s "$PWD/depot/cproc/api" "$depot/lab/api"
        ln -s "$src" "$depot/lab/src/js_service/local"
    fi
    make -j2 -f tool/depot/mk/build_bin_archive js_service/local USER=lab SPEC=x86_64 \
        DEPOT_DIR="$depot" KEEP_BUILD_DIR=1 CC_OLEVEL="-$opt" SERVICE_ROOT="$PWD" \
        CROSS_DEV_PREFIX="$cross" > "$here/../sources/local/service-$opt.log" 2>&1
    target=$depot/lab/bin/x86_64/js_service/local
    readelf --debug-dump=info "$target.build/app/js_service/main.o" 2>/dev/null |
        awk -v opt="-$opt" '/DW_AT_producer/ && !found {if(index($0,opt)) found=1} END {exit !found}'
    printf '%s %s bytes ' "$opt" "$(stat -c %s "$target/js_service")"
    sha256sum "$target/js_service" | cut -d' ' -f1
done

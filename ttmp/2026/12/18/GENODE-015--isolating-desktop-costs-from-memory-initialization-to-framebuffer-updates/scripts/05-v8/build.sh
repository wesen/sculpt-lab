#!/bin/bash
set -euo pipefail
s=$(dirname "$(realpath "$0")")
local=$(realpath "$s/../../sources/local")
w=$(mktemp -d /dev/shm/v8-15.XXXXXXXX)
echo "$w" >"$local/v8-work"
mkdir -p "$w/depot/lab/src/js_service"
ln -s "$PWD/depot/cproc/api" "$w/depot/lab/api"
src=$w/depot/lab/src/js_service/local
cp -a repos/gems/experiments/js_services "$src"
python3 - "$src/src/app/js_service/main.cc" "$s/startup.inc" <<'PY'
import sys
from pathlib import Path
p,inc=map(Path,sys.argv[1:])
code=p.read_text().replace('struct Engine {',inc.read_text()+'\nstruct Engine {')
code=code.replace('    Engine() {','    Engine(std::string const &role) {\n        auto platform_start = read_tsc();')
code=code.replace('        isolate = v8::Isolate::New(params);','''        auto platform_end = read_tsc();
        if (role == "monitor") {
            Genode::log("PERF v8=platform ticks=",platform_end-platform_start);
            probe_v8(params);
        }
        isolate = v8::Isolate::New(params);''').replace('Engine engine;', 'Engine engine {role};')
p.write_text(code)
PY
make -j1 -f tool/depot/mk/build_bin_archive js_service/local USER=lab SPEC=x86_64 \
    DEPOT_DIR="$w/depot" KEEP_BUILD_DIR=1 CC_OLEVEL=-O2 SERVICE_ROOT="$PWD" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
path=/depot/lab/bin/x86_64/js_service/local/js_service
sha256sum "$w$path" build/native-v8/out/obj/v8/libv8_monolith.a
bash "$s/../06-pixels/package.sh" "$w" "$path"

#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
pool=repos/gems/experiments/blink/pool/pool.cc
touch "$pool"
trap 'touch "$pool"' EXIT
bash "$p/01-build.sh" --output "$out" native55 blink_window LD_SCRIPT_DYN="$out/split.ld" DOCUMENT="$out/libdocument.a" "CC_OPT_main=-DFLEET_HEAP -DFLEET_TRIM -DFLEET_CAPACITY -DFLEET_NATIVE"
grep -aq CODE_BACKED "$out/native55.blink_window"
cp build/blink/window.map "$out/native55.map"
bash "$p/02-image.sh" --template "$p"/../sources/local/grants.img --output "$out" native55 \
 js_service="$out/heap55.js_service" blink_window="$out/native55.blink_window" \
 manager=depot/lab/raw/manager/local/service.js fleet=depot/lab/pkg/fleet/local/runtime \
 worker_libc=depot/lab/raw/fleet/local/worker_libc.lib.so

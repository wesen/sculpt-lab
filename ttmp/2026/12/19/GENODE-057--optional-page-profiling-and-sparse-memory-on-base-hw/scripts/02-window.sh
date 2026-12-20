#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
name=$1
flags="-DFLEET_HEAP -DFLEET_TRIM -DFLEET_CAPACITY -DFLEET_NATIVE -DFLEET_PAGE_ACTIVITY -I$PWD/repos/base-hw/include"
if [[ ${2:-} == replay ]];then flags+=" -DFLEET_ACTIVITY_REPLAY"; fi
pool=repos/gems/experiments/blink/pool/pool.cc
touch "$pool"
trap 'touch "$pool"' EXIT
bash "$p/01-build.sh" --output "$out" "$name" blink_window LD_SCRIPT_DYN="$prior/split.ld" \
  DOCUMENT="$prior/libdocument.a" "CC_OPT_main=$flags"
grep -aq 'ADCOUNT ' "$out/$name.blink_window"
cp build/blink/window.map "$out/$name.map"

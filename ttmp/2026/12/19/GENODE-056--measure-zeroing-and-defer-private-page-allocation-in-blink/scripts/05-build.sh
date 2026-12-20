#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
name=$1
flags="-DFLEET_HEAP -DFLEET_TRIM -DFLEET_CAPACITY -DFLEET_NATIVE -DFLEET_PAGED_TABLES"
if [[ ${2:-} == probe ]]; then flags+=" -DFLEET_PAGER_TEST"; fi
python3 -B "$here/04-link.py"
pool=repos/gems/experiments/blink/pool/pool.cc
touch "$pool"
trap 'touch "$pool"' EXIT
bash "$p/01-build.sh" --output "$out" "$name" blink_window LD_SCRIPT_DYN="$out/tables.ld" \
  DOCUMENT="$prior/libdocument.a" "CC_OPT_main=$flags"
python3 -B "$here/04-link.py" "$out/$name.blink_window"
grep -aq 'PAGER56 ' "$out/$name.blink_window"
cp build/blink/window.map "$out/$name.map"

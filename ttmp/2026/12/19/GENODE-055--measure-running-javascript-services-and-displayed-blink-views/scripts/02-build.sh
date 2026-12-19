#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prior=$(realpath "$here"/../../GENODE-053--*/scripts)
mkdir -p "$out"
python3 -B "$prior/03-unwind.py" "$out/split.ld"
if [[ ! -s $out/libdocument.a ]];then
    (cd build/blink/out; python3 -B "$here/01-overlay.py" "$out")
fi
bash "$prior/01-build.sh" --output "$out" heap55 js_service LD_SCRIPT_DYN="$out/split.ld" CC_OPT_main=-DFLEET_HEAP
bash "$prior/01-build.sh" --output "$out" heap55 blink_window LD_SCRIPT_DYN="$out/split.ld" DOCUMENT="$out/libdocument.a" "CC_OPT_main=-DFLEET_HEAP -DFLEET_TRIM"
for app in js_service blink_window;do grep -aq JSHEAP "$out/heap55.$app";done

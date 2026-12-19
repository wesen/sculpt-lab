#!/bin/bash
# Controlled swap in private copies of the tested GENODE-054 slab desktop.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
base=$(realpath "$here"/../../GENODE-054--*/sources/local)
prior=$(realpath "$here"/../../GENODE-053--*/scripts)
name=${1:?new run}
extra=()
case "$2" in
  control) ;;
  slab)
    # This copy of the manager serves only the six windows and eight workers.
    sed "/if(ui){$/a\        route('ROM | label: libc.lib.so','parent | label: worker_libc.lib.so')" "$base/slab54.js" > "$out/$name.js"
    [[ $(grep -c "parent | label: worker_libc.lib.so" "$out/$name.js") == 2 ]]
    node --check "$out/$name.js"
    extra+=("manager=$out/$name.js")
    ;;
  *) exit 1;;
esac
bash "$prior/02-image.sh" --template "$base/slab54.img" --output "$out" "$name" \
    js_service="$out/heap55.js_service" blink_window="$out/heap55.blink_window" "${extra[@]}"

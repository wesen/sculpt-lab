#!/bin/bash
# Reuse the partition extraction and readback logic of GENODE-053.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prev=$(realpath "$here"/../../GENODE-053--*/scripts)
name=${1:?new run}
lib=${2:-"$out/lab/bin/x86_64/libc/slab/libc.lib.so"}
test -f "$lib"
extra=()
if [[ $# -eq 3 ]];then extra+=("js_service=$3");fi
sed "/route('ROM | label: role'.*worker/i\        route('ROM | label: libc.lib.so','parent | label: worker_libc.lib.so')" \
    depot/lab/raw/manager/local/service.js > "$out/$name.js"
grep -q worker_libc "$out/$name.js"
sed '/^  + rom libc.lib.so$/a\  + rom worker_libc.lib.so' \
    depot/lab/pkg/fleet/local/runtime > "$out/$name.runtime"
tool/hid check "$out/$name.runtime"
bash "$prev/02-image.sh" --template "$prev/../sources/local/buffer53.img" --output "$out" "$name" \
    "manager=$out/$name.js" "fleet=$out/$name.runtime" "worker_libc=$lib" "${extra[@]}"

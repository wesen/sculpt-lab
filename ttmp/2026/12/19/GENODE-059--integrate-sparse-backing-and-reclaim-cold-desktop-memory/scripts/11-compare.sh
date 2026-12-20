#!/bin/bash
# Compare routes on the unchanged fine59 image. Run in tmux from the Genode tree.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
r=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
image=$out/fine59.img
candidate=$out/slab59.img
test ! -e "$candidate"
mkdir -p "$out/routing"
stage=$out/routing
sector=$(sgdisk -i 3 "$image" |awk '/First sector:/ {print $3}')
# Inspect the actual control. The package installed in the depot can change separately.
dd if="$image" of="$stage/volume" bs=1M iflag=skip_bytes skip=$((sector*512)) conv=sparse status=none
debugfs -R "dump /depot/lab/raw/manager/local/service.js $stage/control.js" "$stage/volume"
debugfs -R "dump /depot/lab/raw/fleet/local/worker_libc.lib.so $stage/slab.so" "$stage/volume"
debugfs -R "dump /depot/cproc/bin/x86_64/libc/2026-10-27-a/libc.lib.so $stage/jem.so" "$stage/volume"
debugfs -R "dump /depot/lab/bin/x86_64/blink_window/local/blink_window $stage/renderer" "$stage/volume"
cmp "$stage/renderer" "$out/fine59.blink_window"
test -s "$stage/slab.so"
sed "/if(ui){$/a\        route('ROM | label: libc.lib.so','parent | label: worker_libc.lib.so')" "$stage/control.js" > "$stage/view.js"
test "$(grep -c 'parent | label: worker_libc.lib.so' "$stage/control.js")" = 1
test "$(grep -c 'parent | label: worker_libc.lib.so' "$stage/view.js")" = 2
node --check "$stage/view.js"
( cd "$stage"; sha256sum control.js view.js slab.so renderer )
bash "$p/02-image.sh" --template "$image" --output "$out" slab59 manager="$stage/view.js"
for trial in slab59a jem59a jem59b slab59b; do
    disk=$image
    if [[ $trial == slab* ]];then disk=$candidate;fi
    echo "Starting $trial"
    flock /tmp/genode-fleet.lock true
    python3 -B "$r" "$trial" "$disk" --hold-stop
done

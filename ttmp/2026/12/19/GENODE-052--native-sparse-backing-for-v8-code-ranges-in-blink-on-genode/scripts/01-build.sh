#!/bin/bash
# From sculpt-lab/source. A diagnostic link must not replace the normal depot program.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here"/../../../18)
out=$(realpath "$here/../sources/local")
pack=$(realpath "$day"/GENODE-030--*/sources/local/pack)
variant=${1:?control, sparse, stress or release}
name=${2:?unique name}
[[ "$variant" =~ ^(control|sparse|stress|release)$ && "$name" =~ ^[a-zA-Z0-9_-]+$ ]]
test ! -e "$out/$name.img"
test ! -e "$pack/fleet52.img"
work=$(mktemp -d "$out/$name.XXXXXX")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/usr/local/bin:/usr/bin:/bin"
bl=repos/gems/experiments/blink
bin=depot/lab/bin/x86_64/blink_window/local/blink_window
cp -p "$bin" "$work/original"
base=$(dirname "$bin").build
trap 'cp -p "$work/original" "$bin"; cmp "$bin" "$work/original"; if [[ "$variant" != release ]]; then touch "$bl/pool/pool.cc"; fi; echo "Restored depot binary"' EXIT
extra=()
if [[ "$variant" != release ]];then
    (cd build/blink/out; python3 -B "$here/02-overlay.py" "$work" "$variant")
    opts="-DBLINK_WINDOW_POOL -DGENODE_CODE_TRACE -include $here/03-trace.h"
    if [[ "$variant" == stress ]];then opts="$opts -DGENODE_CODE_TEST";fi
    extra=("CC_OPT_pool=$opts" "DOCUMENT=$work/libdocument.a")
fi
# Genode make does not always notice per-file flag changes.
touch "$bl/pool/pool.cc"
make -j1 -C "$base" "${extra[@]}" BLINK_ROOT="$PWD" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
cp -L "$base/bin/blink_window" "$bin"
if [[ "$variant" != release ]];then
    grep -m1 "$work/libdocument.a" build/blink/window.map
    grep -m1 genode_code_trace build/blink/window.map
fi
sha256sum "$bin" > "$out/$name.program"
if [[ "$variant" == release ]]; then cp -p "$bin" "$out/$name.bin"; fi
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet fleet52
cp "$pack/fleet52.img.sha256" "$out/$name-inputs.sha256"
mv "$pack/fleet52.img" "$out/$name.img"
sha256sum "$out/$name.img" > "$out/$name.sha256"

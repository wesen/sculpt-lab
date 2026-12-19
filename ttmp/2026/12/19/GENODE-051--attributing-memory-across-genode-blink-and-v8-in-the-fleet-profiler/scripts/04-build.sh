#!/bin/bash
# Run from the prepared Genode root, with no concurrent builds in this tree.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here"/../../../18)
rebuild=$(realpath "$here"/../../GENODE-042--*/scripts/04-frame.sh)
out="$here/../sources/local"
mkdir -p "$out"
work=$(mktemp -d "$out/build.XXXXXX")
pack=$(realpath "$day"/GENODE-030--*/sources/local/pack)
image=fleet51
variant=${1:-stack}
[[ "$variant" == stack || "$variant" == half || "$variant" == flame ]]
test ! -e "$pack/$image.img"
test ! -e "$out/$variant.img"
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/usr/local/bin:/usr/bin:/bin"
bl=repos/gems/experiments/blink
doc=build/blink/tree/third_party/blink/genode/document.cc
bin=depot/lab/bin/x86_64/blink_window/local/blink_window
cmp "$doc" "$bl/renderer/document.cc"
git diff --exit-code HEAD -- "$bl/src/app/blink_window" "$bl/renderer/document.cc"
cp -p "$bin" "$work/original"
git apply --check "$here/03-probe.patch"
git apply "$here/03-probe.patch"
native=
restore() {
    if [[ -n "$native" ]]; then git apply -R --unidiff-zero "$native"; fi
    git apply -R "$here/03-probe.patch"
    if [[ ! "$doc" -ef "$bl/renderer/document.cc" ]]; then cp "$bl/renderer/document.cc" "$doc"; fi
    cp -p "$work/original" "$bin"
    bash "$rebuild" >"$work/restore.log" 2>&1 || {
        cp -p "$work/original" "$bin"
        echo "Inspect $work/restore.log before the next build"
        return 1
    }
    cmp "$work/original" "$bin" || cp -p "$work/original" "$bin"
    echo "Restored original executable and sources"
}
trap restore EXIT
if [[ "$variant" == flame ]]; then
    patch=$(realpath "$here"/../../GENODE-052--*/scripts/15-native.patch)
    git apply --unidiff-zero "$patch"
    native=$patch
fi
if [[ ! "$doc" -ef "$bl/renderer/document.cc" ]]; then cp "$bl/renderer/document.cc" "$doc"; fi
(
    cd build/blink/out
    obj=obj/third_party/blink/genode/document/document.o
    command=$(ninja -t commands "$obj" | tail -n1)
    [[ "$command" == *"../tree/third_party/blink/genode/document.cc"* ]]
    if [[ "$variant" == flame ]]; then command+=" -g1"; fi
    bash -ec "$command"
    python3 "$here/07-tag-callers.py" "$work" "$variant" >"$work/callers"
)
make -j1 -C "$(dirname "$bin").build" DOCUMENT="$work/libtagged.a" BLINK_ROOT="$PWD" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
cp -L "$(dirname "$bin").build/bin/blink_window" "$bin"
grep -m1 probe_v8_mmap build/blink/window.map
grep -m1 "$work/libtagged.a" build/blink/window.map
cp "$work/callers" "$out/callers.txt"
cp -L "$(dirname "$bin").build/app/blink_window/blink_window" "$out/$variant.elf"
nm -n "$out/$variant.elf" | grep -E ' (_prog_img_beg|__wrap_mmap)$'
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet "$image"
cp -p "$pack/$image.img.sha256" "$out/$variant-inputs.sha256"
mv "$pack/$image.img" "$out/$variant.img"
sha256sum "$out/$variant.img" > "$out/$variant.sha256"

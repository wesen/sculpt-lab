#!/bin/bash
# Generate disposable test payloads outside the normal depot. Never distribute these images.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
root=$PWD
stage=/dev/shm/desk19
variant=${1:?css or recovery}
test "$variant" = css || test "$variant" = recovery
dir=$stage/$variant
html=depot/lab/raw/desktop_shell/local/index.html
pad=depot/lab/bin/x86_64/sketch/local/sketch
mkdir -p "$dir/$(dirname "$html")"
paths=("$html")
if [[ $variant == css ]]; then
    sed 's|</style>|.front header{background:#703f51}</style>|' "$root/$html" > "$dir/$html"
    cmp -s "$root/$html" "$dir/$html" && exit 1
else
    # Block without calling the guest clock. The external replay timeout shuts down QEMU.
    sed 's|</body>|<script>window.addEventListener("keydown",e=>{if(e.key==="z"){genode.log("stall test");for(;;){}}})</script></body>|' "$root/$html" > "$dir/$html"
    grep -q 'stall test' "$dir/$html"
    export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
    src=$dir/src/app/sketch
    mkdir -p "$src" "$dir/$(dirname "$pad")"
    cp repos/gems/experiments/desktop_shell/sketch/src/app/sketch/{main.cc,target.mk} "$src/"
    sed -i '1i #include <base/sleep.h>' "$src/main.cc"
    sed -i 's/clear(); log("SKETCH clear");/log("SKETCH stall test"); sleep_forever();/' "$src/main.cc"
    b=$dir/build
    if [[ ! -e $b/Makefile ]]; then ./tool/create_builddir x86_64 BUILD_DIR="$b"; fi
    sed 's/MAKE += -j4/MAKE += -j1/' build/hw/etc/build.conf > "$b/etc/build.conf"
    echo "REPOSITORIES += $dir" >>"$b/etc/build.conf"
    make -j1 -C "$b" app/sketch KERNEL=hw BOARD=pc \
        CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
    cp -L "$b/bin/sketch" "$dir/$pad"
    paths+=("$pad")
fi
(cd "$dir" && bash "$here/07-refresh.sh" "${paths[@]}")
mv "$stage/updated.img" "$dir/atlas.img"

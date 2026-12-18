#!/bin/bash
# Diagnostic image only. The browser-independent target must be tested again on its own graph.
set -euo pipefail
ticket=$(cd "$(dirname "$0")/.." && pwd)
b=depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64
p=depot/lab/bin/x86_64/blink_window/local
mkdir -p "$p"
cp -L "$p.build/bin/blink_window" "$p/"
readelf -d "$p/blink_window" | grep NEEDED
./repos/gems/experiments/blink/stage "$PWD/$b"
xargs ./tool/depot/dependencies <"$ticket/sources/roots" | grep '/bin/' | LC_ALL=C sort -u >"$ticket/sources/closure"
./tool/pack-sculpt-boot
boot=$PWD/build/boot/disk
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--image-disk_size 1024 --image-grub2-dir $boot --image-bender $boot/boot/bender" \
    make -C build/x86_64 run/sculpt_image KERNEL=sel4 BOARD=pc SCULPT=blink DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
image=${1:-../blink-early-sel4.img}
cp --sparse=always build/x86_64/var/run/sculpt_image.img "$image"
sgdisk --change-name='3:GENODE*' "$image"
sgdisk -v "$image"
./tool/check-sculpt-image "$image" blink
sha256sum "$image"

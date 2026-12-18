#!/bin/bash
# Stage the new private core only in this build's copy of the boot modules.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
early=$PWD/build/headless-lab/early
p=repos/gems/experiments
image=${1:?path for new RAM measurement image}
test ! -e "$image"
browser=${2:-$early/heap-depot/lab/bin/x86_64/web_browser/local/web_browser}
"$p/web_browser/stage" "$early" "$browser" "$PWD/depot"
cp -L depot/lab/bin/x86_64/blink_window/local.build/bin/blink_window depot/lab/bin/x86_64/blink_window/local/
"$p/workspace/stage"
"$p/workspace/stage-desktop"
# Same image builder and independent readback as tool/pack-sculpt-image.
boot=$PWD/build/boot/disk
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
hook=$here/../10-ram-dataspaces/ram-core.inc
test -s "$hook"
RUN_OPT="--image-disk_size 1024 --image-grub2-dir $boot --image-bender $boot/boot/bender --include $hook" \
    make -C build/x86_64 run/sculpt_image KERNEL=sel4 BOARD=pc \
        SCULPT=desktop DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
cp --sparse=always build/x86_64/var/run/sculpt_image.img "$image"
sgdisk --change-name='3:GENODE*' "$image"
sgdisk -v "$image"
./tool/check-sculpt-image "$image" desktop
sha256sum "$image"

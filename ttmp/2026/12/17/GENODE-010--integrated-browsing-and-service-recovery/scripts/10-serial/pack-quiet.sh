#!/bin/bash
set -eu -o pipefail
d=$(cd "$(dirname "$0")/../../.." && pwd)
set -eu
export PATH=$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.local/bin:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin
sha256sum --quiet -c ../desk-observed.img.sha256
hook=$(echo "$d"/GENODE-009--*/scripts/09-selector-test/selector-core.inc)
hook=${1:-$hook}
image=${2:-../desk-quiet.img}
test ! -e "$image"
boot=$PWD/build/boot/disk
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--image-disk_size 1024 --image-grub2-dir $boot --image-bender $boot/boot/bender --include $hook" \
    make -C build/x86_64 run/sculpt_image KERNEL=sel4 BOARD=pc \
        SCULPT=desktop DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
cp --sparse=always build/x86_64/var/run/sculpt_image.img "$image"
sgdisk --change-name='3:GENODE*' "$image"
sgdisk -v "$image"
./tool/check-sculpt-image "$image" desktop
cmp ../desk-observed.img.sha256 "$image.sha256"
sha256sum "$image"

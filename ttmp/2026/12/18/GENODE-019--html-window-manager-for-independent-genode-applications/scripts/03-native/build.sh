#!/bin/bash
# From the Genode source root. Generate the slot from a real browser layout.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
b=/dev/shm/genode19-hw
mkdir -p "$s/../../sources/local"
bash "$s/../02-measure.sh" "$s/../../sources/local/slot.h"
cat "$s/../../sources/local/slot.h"
root=$PWD
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
if [[ ! -e $b/Makefile ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$b"
fi
sed -e 's/MAKE += -j4/MAKE += -j1/' \
    -e "/REPOSITORIES += .*repos\/pc/i REPOSITORIES += $s" \
    build/hw/etc/build.conf >"$b/etc/build.conf"
boot=$root/build/boot/disk
cross=$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--image-grub2-dir $boot --image-bender $boot/boot/bender" \
  make -j1 -C "$b" run/mount19 KERNEL=hw BOARD=pc DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
sha256sum "$b/var/run/mount19.img"

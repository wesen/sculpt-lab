#!/bin/bash
# Run from the prepared Genode source root. The build stays separate from the desktop.
set -euo pipefail
s=$(realpath "$(dirname "$0")")
k=${1:?hw or sel4}
b=/dev/shm/genode15-rpc/$k${2:-}
root=$PWD
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
mkdir -p "$(dirname "$b")"
if [[ ! -e $b/Makefile ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$b"
fi
sed -e 's/MAKE += -j4/MAKE += -j2/' \
    -e "/REPOSITORIES += .*repos\/pc/i REPOSITORIES += $s" \
    build/hw/etc/build.conf >"$b/etc/build.conf"
if [[ ${2:-} == -fault ]]; then
    touch "$b/rpc15_pager"
elif [[ ${2:-} == -clock ]]; then
    clock=$(realpath "$s"/../../../GENODE-014--*/sources/local/clock/bin/sel4-pc)
    cp "$clock" "$b/rpc15_clock"
fi
boot=$root/build/boot/disk
cross=$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--image-grub2-dir $boot --image-bender $boot/boot/bender" \
  make -j2 -C "$b" run/rpc15 KERNEL="$k" BOARD=pc DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
test -s "$b/var/run/rpc15.img"
if [[ ${2:-} == -clock ]]; then
    cmp "$b/rpc15_clock" "$b/var/run/rpc15/boot/sel4"
fi
sha256sum "$b/var/run/rpc15.img"

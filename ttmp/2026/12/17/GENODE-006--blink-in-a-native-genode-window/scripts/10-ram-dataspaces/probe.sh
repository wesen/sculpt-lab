#!/bin/bash
# Run from the Genode checkout after build.sh. No shared build or image.
set -euo pipefail
root=$(pwd -P)
experiment=$(cd "$(dirname "$0")" && pwd -P)
build=$(cd "$experiment/../../sources/local/ram-dataspaces" && pwd -P)
grep -Fxq "GENODE_DIR := $root" "$build/etc/build.conf"
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
run_opt="--include $experiment/ram-core.inc --include power_on/qemu --include log/qemu"
run_opt+=" --include image/disk --include boot_dir/sel4 --image-grub2-dir $root/build/boot/disk"
run_opt+=" --image-bender $root/build/boot/disk/boot/bender"
sha256sum "$build/bin/"{sel4-pc,core-sel4.a}
make -j2 -C "$build" run/ram_probe KERNEL=sel4 BOARD=pc RUN_OPT="$run_opt" \
    'QEMU_OPT=-display none -accel kvm -cpu host -m 1536' \
    CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
du -sh "$build"

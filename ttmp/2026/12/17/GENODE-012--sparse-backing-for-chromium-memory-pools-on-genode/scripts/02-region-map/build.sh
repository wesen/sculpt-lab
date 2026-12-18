#!/bin/bash
# Run in the prepared Genode source checkout. All artifacts stay in this ticket.
set -euo pipefail
root=$(pwd -P)
experiment=$(cd "$(dirname "$0")" && pwd -P)
mkdir -p "$experiment/../../sources/local"
build=$(cd "$experiment/../../sources/local" && pwd -P)/region-map
test -f "$root/repos/base-sel4/src/core/include/vm_space.h"
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
if [[ ! -e "$build" ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$build"
    cat > "$build/etc/build.conf" <<EOF
GENODE_DIR := $root
BASE_DIR := $root/repos/base
CONTRIB_DIR := $root/contrib
BOARD := pc
KERNEL := sel4
REPOSITORIES := $experiment $root/repos/base-sel4 $root/repos/base $root/repos/os
CC_OLEVEL := -O2 -g0
QEMU_OPT := -display none -accel kvm -cpu host
EOF
fi
grep -Fxq "GENODE_DIR := $root" "$build/etc/build.conf"
observer="$experiment/../../../GENODE-006--blink-in-a-native-genode-window/scripts/10-ram-dataspaces/ram-core.inc"
run_opt="--include $observer --include power_on/qemu --include log/qemu --include image/disk --include boot_dir/sel4"
run_opt+=" --image-grub2-dir $root/build/boot/disk --image-bender $root/build/boot/disk/boot/bender"
make -j2 -C "$build" run/region_pool KERNEL=sel4 BOARD=pc RUN_OPT="$run_opt" \
    CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
du -sh "$build"

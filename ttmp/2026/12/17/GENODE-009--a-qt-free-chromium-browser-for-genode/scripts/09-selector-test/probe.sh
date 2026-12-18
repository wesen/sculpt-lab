#!/bin/bash
# Run from the same Genode checkout as build.sh.
set -euo pipefail
root=$(pwd -P)
experiment=$(cd "$(dirname "$0")" && pwd -P)
build=$(cd "$experiment/../../sources/local/selectors" && pwd -P)
grep -Fxq "GENODE_DIR := $root" "$build/etc/build.conf"
export PATH="$experiment/tools:$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
depot="$root/depot/genodelabs/bin/x86_64"
sha256sum "$build/bin/sel4-pc" "$depot/base-sel4-x86/2026-12-16/ld.lib.so" "$depot/init/2026-10-26/init"
run_opt="--include power_on/qemu --include log/qemu --include image/disk --include boot_dir/sel4"
run_opt+=" --image-grub2-dir $root/build/boot/disk --image-bender $root/build/boot/disk/boot/bender"
for mode in original candidate; do
    echo "Selector probe mode $mode"
    if [[ $mode == original ]]; then
        sha256sum "$depot/base-sel4-x86/2026-12-16/core-sel4.a"
    else
        run_opt="--include $experiment/selector-core.inc $run_opt"
    fi
    make -j2 -C "$build" run/selector_pages KERNEL=sel4 BOARD=pc RUN_OPT="$run_opt" \
        CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
    sha256sum "$build/bin/selector_pages"
done
du -sh "$build"

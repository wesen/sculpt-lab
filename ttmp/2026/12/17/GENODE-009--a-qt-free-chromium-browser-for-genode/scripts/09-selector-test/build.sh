#!/bin/bash
# Run from the Genode source checkout. All products are private to the ticket.
set -euo pipefail
root=$(pwd -P)
experiment=$(cd "$(dirname "$0")" && pwd -P)
mkdir -p "$experiment/../../sources/local"
build=$(cd "$experiment/../../sources/local" && pwd -P)/selectors
test -f "$root/repos/base-sel4/src/core/include/vm_space.h"
test -x "$root/build/venv/bin/cmake"
export PATH="$experiment/tools:$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
if [[ ! -e "$build" ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$build"
    cat > "$build/etc/build.conf" <<EOF
GENODE_DIR := $root
BASE_DIR := $root/repos/base
CONTRIB_DIR := $root/contrib
BOARD := pc
KERNEL := sel4
CROSS_DEV_PREFIX := $root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
REPOSITORIES := $experiment $root/repos/base-sel4 $root/repos/base $root/repos/os
CC_OLEVEL := -O2 -g0
QEMU_OPT := -display none -accel kvm -cpu host
EOF
fi
grep -Fxq "GENODE_DIR := $root" "$build/etc/build.conf"
make -j2 -C "$build" kernel/sel4 core/sel4 KERNEL=sel4 BOARD=pc \
    CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
sha256sum "$build/bin/"{sel4-pc,core-sel4.a}
du -sh "$build"

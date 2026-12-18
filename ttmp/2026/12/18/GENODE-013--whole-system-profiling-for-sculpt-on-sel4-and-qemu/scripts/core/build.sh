#!/bin/bash
# Run at the Genode root. Keep probe code in a dedicated source copy.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
d=$(realpath "$here"/../../../../17)
selector=$(echo "$d"/GENODE-009--*/scripts/09-selector-test)
build=$(realpath "$here/../../sources")/local/core
root=$PWD
export PATH="$selector/tools:$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin"
mkdir -p "$here/../../sources/local"
if [[ ! -e $build ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$build"
    cp -a repos/base-sel4 "$build/base-sel4"
    patch -p1 -d "$build/base-sel4" < "$here/phases.patch"
    cat > "$build/etc/build.conf" <<EOF
GENODE_DIR := $root
BASE_DIR := $root/repos/base
CONTRIB_DIR := $root/contrib
BOARD := pc
KERNEL := sel4
CROSS_DEV_PREFIX := $root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
REPOSITORIES := $build/base-sel4 $root/repos/base $root/repos/os
CC_OLEVEL := -O2 -g0
EOF
fi
if ! grep -q "stage=registry" "$build/base-sel4/src/core/spec/x86_64/vm_space.cc"; then
    patch -p1 -d "$build/base-sel4" < "$here/mapping.patch"
fi
make -j2 -C "$build" kernel/sel4 core/sel4 KERNEL=sel4 BOARD=pc \
    CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
sha256sum "$build/bin/"{sel4-pc,core-sel4.a}

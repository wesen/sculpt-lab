#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prior=$(realpath "$here"/../../GENODE-053--*/scripts)
b=$out/core
mkdir -p "$b/etc"
cp build/hw/etc/specs.conf "$b/etc/"
if ! test -e "$b/Makefile"; then ln -s "$PWD/tool/builddir/build.mk" "$b/Makefile"; fi
cat > "$b/etc/build.conf" <<EOF
GENODE_DIR := $PWD
BASE_DIR := $PWD/repos/base
CONTRIB_DIR := $PWD/contrib
BOARD := pc
KERNEL := hw
CROSS_DEV_PREFIX := $PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
REPOSITORIES := $PWD/repos/base-hw $PWD/repos/base $PWD/repos/os
CC_OLEVEL := -O2 -g0 -DFLEET_PAGE_ACTIVITY
EOF
make -j4 -C "$b" core/hw KERNEL=hw BOARD=pc CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0 -DFLEET_PAGE_ACTIVITY'
nm -C "$b/bin/core-hw-pc.a" > "$out/core.sym"
grep -F 'Platform_pd::activity(' "$out/core.sym" >/dev/null
test ! -e "$out/grants.img"
sed -e "s|^here=.*|here=$here|" -e 's/grants53/map57/g' "$prior/05-grants.sh" > "$out/pack-core.sh"
bash "$out/pack-core.sh"

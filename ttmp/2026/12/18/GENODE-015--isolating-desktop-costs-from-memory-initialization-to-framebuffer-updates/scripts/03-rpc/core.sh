#!/bin/bash
# Compile only the new pager object in a private build and insert it in a
# private copy of the depot core. The measured timing run never uses it.
set -euo pipefail
s=$(realpath "$(dirname "$0")")
root=$PWD
k=$1
tmp=/dev/shm/genode15-rpc/pager-$k
mkdir -p "$(dirname "$tmp")"
p=$(realpath "$s"/../../../../17/GENODE-009--*/scripts/09-selector-test/tools)
export PATH="$p:$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
cross=$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
if ! test -f "$tmp/Makefile"; then
    ./tool/create_builddir x86_64 BUILD_DIR="$tmp"
fi
if ! test -d "$tmp/base-$k"; then cp -a "repos/base-$k" "$tmp/"; fi
a=core-sel4
pkg=base-sel4-x86
if [[ "$k" == hw ]]; then a=core-hw-pc; pkg=base-hw-pc; fi
sed -e 's/MAKE += -j4/MAKE += -j2/' \
    -e "s@REPOSITORIES += .*repos/base-.*@REPOSITORIES += $tmp/base-$k@" \
    build/hw/etc/build.conf > "$tmp/etc/build.conf"
mk=lib/mk/spec/x86_64/$a.mk
cp "repos/base-$k/$mk" "$tmp/base-$k/$mk"
cat >> "$tmp/base-$k/$mk" <<'MAKE'

SRC_CC := region_map_component.cc
SRC_S :=
vpath %
vpath region_map_component.cc
vpath region_map_component.cc $(REP_DIR)/probe
MAKE
mkdir -p "$tmp/base-$k/probe"
sed '/^Pager_object::Pager_result Rm_client::pager(Ipc_pager &pager)/{n;r '"$s"'/fault.inc
}' repos/base/src/core/region_map_component.cc > "$tmp/base-$k/probe/region_map_component.cc"
grep -q 'RPC15 faults' "$tmp/base-$k/probe/region_map_component.cc"
make -C "$tmp" -j1 "core/$k" KERNEL="$k" BOARD=pc CROSS_DEV_PREFIX="$cross" 'CC_OLEVEL=-O2 -g0'
grep -aq 'RPC15 faults' "$tmp/var/libcache/$a/region_map_component.o"
cp depot/genodelabs/bin/x86_64/"$pkg"/20??-??-??/"$a.a" "$tmp/"
"${cross}ar" r "$tmp/$a.a" "$tmp/var/libcache/$a/region_map_component.o"
"${cross}ar" p "$tmp/$a.a" region_map_component.o | cmp - "$tmp/var/libcache/$a/region_map_component.o"
echo "RPC15 pager staged $tmp/$a.a"

#!/bin/bash
# The generated server is found before repos/os in this private build only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/../sources/local/build
root=$PWD
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin"
if [[ ! -f $build/Makefile ]]; then
    ./tool/create_builddir x86_64 BUILD_DIR="$build"
fi
build=$(realpath "$build")
server=src/server/cached_fs_rom
mkdir -p "$build/probe/$server"
cp repos/os/$server/{target.mk,session_requests.h} "$build/probe/$server/"
python3 "$here/instrument.py" "repos/os/$server/main.cc" "$build/probe/$server/main.cc"
cat >"$build/etc/build.conf" <<EOF
GENODE_DIR := $root
BASE_DIR := $root/repos/base
CONTRIB_DIR := $root/contrib
BOARD := pc
KERNEL := sel4
CROSS_DEV_PREFIX := $root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
REPOSITORIES := $build/probe $root/repos/base-sel4 $root/repos/base $root/repos/os
CC_OLEVEL := -O2 -g0
EOF
make -j3 -C "$build" server/cached_fs_rom BOARD=pc KERNEL=sel4 'CC_OLEVEL=-O2 -g0' \
    CROSS_DEV_PREFIX="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
grep -aq 'PERF rom=begin' "$build/bin/cached_fs_rom"
sha256sum "$build/bin/cached_fs_rom"

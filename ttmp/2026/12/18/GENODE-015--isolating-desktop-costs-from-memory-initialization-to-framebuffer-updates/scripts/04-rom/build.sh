#!/bin/bash
set -euo pipefail
s=$(dirname "$(realpath "$0")")
g=$(realpath "$s"/../../../GENODE-014--*)
b=$(realpath "$s/../../sources/local")/rom
mode=${1:?normal or half}
[[ $mode == normal || $mode == half ]]
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
if [[ ! -f "$b/Makefile" ]]; then ./tool/create_builddir x86_64 BUILD_DIR="$b"; fi
server=src/server/cached_fs_rom
mkdir -p "$b/probe/$server"
cp repos/os/$server/{target.mk,session_requests.h} "$b/probe/$server/"
python3 -B "$s/instrument.py" "$b/probe/$server/main.cc" "$mode"
sed -e "s|$g/sources/local/build/probe|$b/probe|" -e 's|repos/base-sel4|repos/base-hw|g; s|KERNEL := sel4|KERNEL := hw|' "$g/sources/local/build/etc/build.conf" >"$b/etc/build.conf"
make -C "$b" -j2 server/cached_fs_rom KERNEL=hw BOARD=pc 'CC_OLEVEL=-O2 -g0' CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
grep -aq 'PERF fill=' "$b/bin/cached_fs_rom"
sha256sum "$b/bin/cached_fs_rom"
bash "$g/scripts/06-pack-hw.sh" "$b/$mode.img" "$s/probe.inc"

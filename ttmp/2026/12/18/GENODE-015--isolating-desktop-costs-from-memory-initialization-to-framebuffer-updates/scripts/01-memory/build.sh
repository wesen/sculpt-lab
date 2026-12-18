#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
bits=${1:-8}
case $bits in 8|12) ;; *) exit 2 ;; esac
work=$(realpath "$here/../../sources/local")/memory$bits
old=$(realpath "$here"/../../../GENODE-014--*)
tools=$(realpath "$here"/../../../../17/GENODE-009--*/scripts/09-selector-test/tools)
export PATH="$tools:$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
mkdir -p "$work"
src=$work/sel4
build=$work/build
if [[ ! -d $src ]]; then cp -a "$old/sources/local/sel4" "$src";fi
for file in api/syscall.c object/untyped.c; do cp "$old/sources/local/sel4/src/$file" "$src/src/$file";done
python3 -B "$here/instrument.py" "$src"
if [[ $bits == 12 ]]; then
    sed -i '/KernelResetChunkBits RESET_CHUNK_BITS/,/UNQUOTE/s/DEFAULT 8$/DEFAULT 12/' "$src/config.cmake"
fi
if [[ ! -f $build/Makefile ]]; then ./tool/create_builddir x86_64 BUILD_DIR="$build";fi
cp "$old/sources/local/build/etc/build.conf" "$build/etc/build.conf"
make -C "$build" -j2 kernel/sel4 KERNEL=sel4 BOARD=pc SEL4_DIR="$src" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
cfg=var/libcache/kernel-sel4-pc/gen_config/kernel/gen_config.h
sed "s/CONFIG_RESET_CHUNK_BITS  8$/CONFIG_RESET_CHUNK_BITS  $bits/" "$old/sources/local/clock/$cfg" | cmp - "$build/$cfg"
grep -aq 'PERF kernel=retype' "$build/bin/sel4-pc"
sha256sum "$build/bin/sel4-pc"
# Replace the file inside a private copy of the lab's third GPT partition.
image=$work/retype.img
cp --sparse=always ../desk-budget.img "$image"
read -r start size < <(fdisk -l "$image" |awk '$1 ~ /img3$/ {print $2,$4}')
dd if="$image" of="$work/fs" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*size)) conv=sparse status=none
debugfs -w -R 'rm /boot/sel4' "$work/fs"
debugfs -w -R "write $build/bin/sel4-pc /boot/sel4" "$work/fs"
debugfs -R "cat /boot/sel4" "$work/fs" | cmp - "$build/bin/sel4-pc"
dd if="$work/fs" of="$image" bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum "$image"

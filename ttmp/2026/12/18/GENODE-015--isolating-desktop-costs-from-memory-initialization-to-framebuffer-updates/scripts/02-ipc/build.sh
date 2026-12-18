#!/bin/bash
# From the prepared sculpt-lab/source checkout. The original image is read only.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
j=$(realpath "$s"/../..)
ctrl=$(realpath "$j"/../GENODE-013--*)
old=$(realpath "$j"/../GENODE-014--*)
lib="$ctrl/sources/local/core/var/libcache"
inc="$lib/syscall-sel4-pc/include"
b=${1:?private scratch directory}
mkdir -p "$b"
b=$(realpath "$b")
cc="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-g++"
rev=18f9d5f079bc23551eccbdc2202cae95c72c69d7
if [[ ! -f "$b/ipc64.h" ]]; then
    curl -fsSL "https://raw.githubusercontent.com/seL4/sel4bench/$rev/libsel4benchsupport/sel4_arch_include/x86_64/sel4_arch/ipc.h" -o "$b/ipc64.h"
fi
echo "6da8f8ea812ec99dbd6917507199d5a10ab34a97ed04145d95743ff8189fb327  $b/ipc64.h" | sha256sum --check
ref=$lib/kernel-sel4-pc
trial=$old/sources/local/clock/var/libcache/kernel-sel4-pc
cfg=gen_config/kernel/gen_config.h
cmp "$ref/$cfg" "$trial/$cfg"
grep -E 'CONFIG_(BENCHMARK_TRACK_UTILISATION|PRINTING|SYSCALL |FASTPATH |MAX_NUM_NODES|KERNEL_MCS|KERNEL_SKIM_WINDOW|ENABLE_SMP_SUPPORT)' "$ref/$cfg"
flags=()
case "${2:-desktop}" in
    desktop) flags+=(-DACTIVATE_LOG) ;;
    early) ;;
    *) exit 2 ;;
esac
"$cc" "${flags[@]}" -m64 -O2 -Wall -ffreestanding -fno-exceptions -fno-rtti -fno-pie -mno-red-zone -nostdlib -static -no-pie -DNDEBUG -I"$inc" -I"$inc/sel4" -Irepos/base-sel4/include -I"$b" -Wl,--build-id=none,-T,"$s/root.ld" -o "$b/ipc.elf" "$s/root.cc"
"$cc" --version | head -1
sha256sum "$b/ipc.elf" "$ref/$cfg" "$ref/kernel.elf.strip" "$trial/kernel.elf.strip"
# Keep GRUB, bender and the 1 GiB ext2 partition, change only two boot files.
disk=../desk-budget.img
fdisk -l "$disk" | tail -1
test "$(stat -c %s "$disk")" = 1087373312
cp --sparse=always "$disk" "$b/ref.img"
dd if="$disk" of="$b/fs" bs=1M skip=12 count=1024 conv=sparse status=none
debugfs -R 'cat /boot/grub/grub.cfg' "$b/fs"
debugfs -R 'cat /boot/sel4' "$b/fs" | cmp - "$ref/kernel.elf.strip"
replace() {
    printf 'rm /boot/%s\nwrite %s /boot/%s\n' "$1" "$2" "$1" | debugfs -w -f - "$b/fs"
    debugfs -R "cat /boot/$1" "$b/fs" | cmp - "$2"
}
replace image.elf "$b/ipc.elf"
dd if="$b/fs" of="$b/ref.img" bs=1M seek=12 conv=notrunc status=none
cp --sparse=always "$b/ref.img" "$b/trial.img"
replace sel4 "$trial/kernel.elf.strip"
dd if="$b/fs" of="$b/trial.img" bs=1M seek=12 conv=notrunc status=none
for kind in ref trial; do
    kernel=$ref/kernel.elf.strip
    if [[ $kind == trial ]]; then kernel=$trial/kernel.elf.strip; fi
    dd if="$b/$kind.img" of="$b/fs" bs=1M skip=12 count=1024 status=none
    debugfs -R 'cat /boot/image.elf' "$b/fs" | cmp - "$b/ipc.elf"
    debugfs -R 'cat /boot/sel4' "$b/fs" | cmp - "$kernel"
    echo "$kind kernel and payload read back"
done
echo "IPC15 images ready"

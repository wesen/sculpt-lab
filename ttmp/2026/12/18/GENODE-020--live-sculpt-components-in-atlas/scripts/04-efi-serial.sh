#!/bin/bash
set -euo pipefail
image=../atlas-hw.img
test -f "$image"
dest=/dev/shm/desk19/atlas-efi.img
partition=/dev/shm/desk19/efi-test.ext2
config=/dev/shm/desk19/efi-grub.cfg
first=$(sgdisk -i 3 "$image" | awk '/First sector/ {print $3}')
n=$(sgdisk -i 3 "$image" | awk '/Partition size/ {print $3}')
dd if="$image" of="$partition" bs=1M iflag=skip_bytes,count_bytes skip=$((512*first)) count=$((512*n)) status=none
debugfs -R 'cat /boot/grub/grub.cfg' "$partition" | sed 's/serial intel_hwp_performance/serial intel_hwp_performance serial_fallback/' > "$config"
grep serial_fallback "$config"
debugfs -w -R 'rm /boot/grub/grub.cfg' "$partition"
debugfs -w -R "write $config /boot/grub/grub.cfg" "$partition"
debugfs -R 'cat /boot/grub/grub.cfg' "$partition" | cmp - "$config"
e2fsck -fn "$partition"
cp --sparse=always "$image" "$dest"
dd if="$partition" of="$dest" bs=1M oflag=seek_bytes seek=$((512*first)) conv=notrunc status=none
sha256sum "$dest"

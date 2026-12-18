#!/bin/bash
set -euo pipefail
wt=${1:?RAM-backed scratch path}
[[ $wt == /dev/shm/* && -d $wt ]]
base=../desk-hw.img
image=$wt/pixels.img
part=$wt/guest.ext2
path=${2:-/depot/lab/bin/x86_64/web_browser/local/web_browser}
# Update only our private copy of the ext2 partition.
start=$(sgdisk -i 3 "$base" | awk '/First sector/ {print $3}')
n=$(sgdisk -i 3 "$base" | awk '/Partition size/ {print $3}')
dd if="$base" of="$part" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*n)) status=none
debugfs -w -R "rm $path" "$part"
debugfs -w -R "write $wt$path $path" "$part"
debugfs -w -R "set_inode_field $path mode 0100755" "$part"
debugfs -R "cat $path" "$part" | cmp - "$wt$path"
e2fsck -fn "$part"
cp --sparse=always "$base" "$image"
dd if="$part" of="$image" bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum "$image"
echo COMPLETE

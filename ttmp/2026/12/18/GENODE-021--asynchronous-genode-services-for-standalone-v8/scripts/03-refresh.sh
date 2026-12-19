#!/bin/bash
# Update staged ELF or raw assets in a derived development image.
set -euo pipefail
dir=/dev/shm/genode21
if [[ $1 == fleet ]];then dir=$(realpath "$(dirname "$0")"/../../GENODE-030--*/sources/local)/pack;fi
base=$dir/$1.img
if [[ $1 == /* ]];then dir=$(dirname "$1");base=$1.img;fi
image=$dir/$2.img
part=$dir/$2.ext2
shift 2
[[ $base != "$image" && $# -gt 0 ]]
start=$(sgdisk -i3 "$base" | awk '/First sector/ {print $3}')
length=$(sgdisk -i3 "$base" | awk '/Partition size/ {print $3}')
dd if="$base" of="$part" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*length)) conv=sparse status=none
for path; do
    [[ $path == depot/lab/* && $path != *..* && -s $path ]]
    debugfs -R "stat /$path" "$part" | grep 'Inode:'
    debugfs -w -R "rm /$path" "$part"
    debugfs -w -R "write $path /$path" "$part"
    if [[ $path = */bin/* ]]; then debugfs -w -R "set_inode_field /$path mode 0100755" "$part"; fi
    debugfs -R "cat /$path" "$part" | cmp - "$path"
done
e2fsck -fn "$part"
cp --sparse=always "$base" "$image"
dd if="$part" of="$image" bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum "$image"

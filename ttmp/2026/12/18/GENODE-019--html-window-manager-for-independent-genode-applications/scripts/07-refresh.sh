#!/bin/bash
# Replace selected payloads in a private copy, preserving the verified boot image.
# Uses the GENODE-015 debugfs method. Pass paths relative to the Genode source root.
set -euo pipefail
stage=/dev/shm/desk19
base=$stage/pack/atlas.img
part=$stage/atlas.ext2
image=$stage/updated.img
test "$#" -gt 0
start=$(sgdisk -i 3 "$base" | awk '/First sector/ {print $3}')
n=$(sgdisk -i 3 "$base" | awk '/Partition size/ {print $3}')
dd if="$base" of="$part" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*n)) status=none
for path; do
    [[ $path = depot/lab/* && $path != *..* && -s $path ]]
    debugfs -w -R "rm /$path" "$part"
    debugfs -w -R "write $path /$path" "$part"
    if [[ $path = */bin/* ]]; then debugfs -w -R "set_inode_field /$path mode 0100755" "$part"; fi
    debugfs -R "cat /$path" "$part" | cmp - "$path"
    sha256sum "$path"
done
e2fsck -fn "$part"
cp --sparse=always "$base" "$image"
dd if="$part" of="$image" bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum "$image"

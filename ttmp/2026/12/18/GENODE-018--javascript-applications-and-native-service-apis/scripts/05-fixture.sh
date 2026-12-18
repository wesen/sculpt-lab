#!/bin/bash
# Only the synthetic test disk is read here, after stopping its guest.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
cd /dev/shm/genode18
volume() {
    start=$(sgdisk -i3 "$1.img" | awk '/First sector:/ {print $3}')
    n=$(sgdisk -i3 "$1.img" | awk '/Partition size:/ {print $3}')
    dd if="$1.img" of="$1.ext2" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*n)) conv=sparse status=none
}
qemu-img convert -O raw "$here/../sources/local/seed.qcow2" seed.img
volume seed
file=/recall/notes_store/recall/note.json
debugfs -R "cat $file" seed.ext2 >fixture.json
python3 -c 'import json; s=json.load(open("fixture.json"));assert s["revision"]==1 and s["ack"]=={"generation":"probe18","seq":2}'
volume notes
for dir in /recall /recall/notes_store /recall/notes_store/recall; do debugfs -w -R "mkdir $dir" notes.ext2; done
debugfs -w -R "write fixture.json $file" notes.ext2
debugfs -R "cat $file" notes.ext2 | cmp - fixture.json
e2fsck -fn notes.ext2
cp --sparse=always notes.img seeded.img
dd if=notes.ext2 of=seeded.img bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum fixture.json seeded.img

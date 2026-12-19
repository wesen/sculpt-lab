#!/bin/bash
# From the prepared source tree. Keep all changes in a new ext2 image.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
release=$(realpath "$here"/../../GENODE-052--*/sources/local/release52.img)
if [[ $1 == --template ]];then release=$(realpath "$2");shift 2;fi
if [[ $1 == --output ]];then out=$(realpath "$2");shift 2;fi
name=${1:?unique recording}
shift
[[ $name =~ ^[a-zA-Z0-9_]+$ && ! -e "$out/$name.img" ]]
work=$(mktemp -d "$out/work.XXXXXXXX")
trap 'rm -f "$work/volume" "$work/readback"; rmdir "$work"' EXIT
part=$(sgdisk -i 3 "$release")
start=$(awk '/First sector:/ {print $3}' <<<"$part")
sectors=$(awk '/Partition size:/ {print $3}' <<<"$part")
cp --sparse=always "$release" "$out/$name.img"
dd if="$release" of="$work/volume" bs=1M iflag=skip_bytes,count_bytes skip=$((512*start)) count=$((512*sectors)) conv=sparse status=none
for pair in "$@";do
    binary=${pair%%=*}
    file=${pair#*=}
    case "$binary" in
        js_service|blink_window) dest=/depot/lab/bin/x86_64/$binary/local/$binary;;
        manager) dest=/depot/lab/raw/manager/local/service.js;;
        fleet) dest=/depot/lab/pkg/fleet/local/runtime;;
        worker_libc) dest=/depot/lab/raw/fleet/local/worker_libc.lib.so;;
        *) exit 1;;
    esac
    if [[ $binary != worker_libc ]];then debugfs -w -R "rm $dest" "$work/volume";fi
    debugfs -w -R "write $file $dest" "$work/volume"
    debugfs -R "dump $dest $work/readback" "$work/volume"
    cmp "$file" "$work/readback"
    sha256sum "$file"
done
dd if="$work/volume" of="$out/$name.img" bs=1M oflag=seek_bytes seek=$((512*start)) conv=notrunc status=none
sha256sum "$out/$name.img"

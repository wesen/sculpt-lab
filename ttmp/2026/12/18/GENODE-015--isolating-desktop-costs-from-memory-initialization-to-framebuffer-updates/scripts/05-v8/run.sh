#!/bin/bash
set -eu
s=$(dirname "$(realpath "$0")")
rec=$(realpath "$s"/../../../../17/GENODE-010--*/scripts/10-serial)
w=$(cat "$s/../../sources/local/v8-work")
for tag in "$@"; do
    flock /tmp/genode15-qemu.lock python3 -B "$rec/profile.py" "$tag" --image "$w/pixels.img" --memfd
done

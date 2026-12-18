#!/bin/bash
set -eu
s=$(dirname "$(realpath "$0")")
rec=$(realpath "$s"/../../../../17/GENODE-010--*/scripts/10-serial)
img=$(realpath "$s/../../sources/local/rom")
prefix=${1:?prefix}
shift
for trial in "$@";do
    mode=${trial%[0-9]}
    flock /tmp/genode15-qemu.lock python3 -B "$rec/profile.py" "$prefix-$trial" \
        --image "$img/$mode.img" --memfd --block-stats --sample-ms 50
done

#!/bin/bash
# Serialize with all other GENODE-015 guest measurements.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
b=$(realpath "$1")
tag=$2
shift 2
for candidate in "$@"; do
    flock /tmp/genode15-qemu.lock python3 -B "$s/capture.py" "ipc15-$tag-$candidate" "$b/$candidate.img"
done

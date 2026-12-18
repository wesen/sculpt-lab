#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
image=${2:-/dev/shm/desk19/pack/atlas.img}
mkdir -p "$here/../sources/local"
exec flock /tmp/genode15-qemu.lock bash "$boot" "$image" "${1:?run name}" '' 2 8192 memfd > "$here/../sources/local/$1.serial" 2>&1

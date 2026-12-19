#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
mkdir -p "$here/../sources/local"
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
exec flock /tmp/genode15-qemu.lock bash "$boot" "/dev/shm/genode21/$1.img" "$2" "${3:-}" 2 8192 memfd "" none "" "${4:-}" > "$here/../sources/local/$2.serial" 2>&1

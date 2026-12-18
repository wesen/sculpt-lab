#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
exec flock /tmp/genode15-qemu.lock bash "$boot" "/dev/shm/genode18/$1.img" "$2" "${3:-}" 2 8192 memfd > "$here/../sources/local/$2.serial" 2>&1

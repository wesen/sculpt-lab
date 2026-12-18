#!/bin/bash
# One process at a time under flock. Use stock / atlas in both orders.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
bench=$(realpath "$here"/../../GENODE-015--*/scripts/06-pixels/run.py)
dir=$here/../sources/local/costs
mkdir -p "$dir" /dev/shm/desk19
case "$1" in
    stock) image=../desk-hw.img ;;
    atlas) image=/dev/shm/desk19/pack/atlas.img ;;
esac
sha256sum "$image"
exec flock /tmp/genode15-qemu.lock python3 -B "$bench" /dev/shm/desk19 "$2" "$image" "$1" "$dir"

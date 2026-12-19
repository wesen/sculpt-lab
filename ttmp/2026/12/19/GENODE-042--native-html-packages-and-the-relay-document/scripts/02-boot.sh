#!/bin/bash
# From the Genode root. Arguments are the guest, overlay and optional image stem.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
logs=$here/../sources/local
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
image=${3:-release}
overlay=$2
[[ $image = /* ]] || image="$logs/$image"
[[ $overlay = /* ]] || overlay="$logs/$overlay"
logs=$(dirname "$overlay")
umask 077
exec flock -n /tmp/genode-fleet.lock bash "$boot" "$image.img" "$1" "$overlay.qcow2" 2 12288 memfd "" "${4:-none}" "" fleet >"$logs/$1.serial" 2>&1

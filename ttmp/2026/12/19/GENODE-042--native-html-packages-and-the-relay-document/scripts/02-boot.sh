#!/bin/bash
# From the Genode root. Arguments are the guest, overlay and optional image stem.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
logs=$here/../sources/local
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
umask 077
exec flock -n /tmp/genode-fleet.lock bash "$boot" "$logs/${3:-release}.img" "$1" "$logs/$2.qcow2" 2 12288 memfd "" "${4:-none}" "" fleet >"$logs/$1.serial" 2>&1

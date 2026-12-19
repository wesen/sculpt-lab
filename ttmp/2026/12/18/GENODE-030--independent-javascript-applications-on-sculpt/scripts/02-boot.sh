#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
logs=$here/../sources/local
mkdir -p "$logs"
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
umask 077
exec flock /tmp/genode-fleet.lock bash "$boot" "$logs/pack/$1.img" "$2" "$logs/$3.qcow2" 2 12288 memfd "" none "" fleet >"$logs/$2.serial" 2>&1

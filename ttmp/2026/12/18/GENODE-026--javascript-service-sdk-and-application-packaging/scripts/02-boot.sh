#!/bin/bash
# From the Genode checkout, use separate monitor, port and disk from Notebook.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
logs=$here/../sources/local
mkdir -p "$logs"
umask 077
exec flock /tmp/genode-studio.lock bash "$boot" "/dev/shm/genode21/$1.img" "$2" "$logs/$3.qcow2" 2 8192 memfd "" none "" studio >"$logs/$2.serial" 2>&1

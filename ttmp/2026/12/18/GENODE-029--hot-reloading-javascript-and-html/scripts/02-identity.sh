#!/bin/bash
# Run from the Genode root with a Studio VM active. Pass its monitor name and backing image stem.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
log=$(echo "$day"/GENODE-026--*/sources/local/"$1.serial")
sha256sum "/dev/shm/genode21/$2.img"
bash "$day"/GENODE-026--*/scripts/05-native.sh
sha256sum depot/lab/bin/x86_64/studio_serial/local/pc_uart
ss -H -ltnp 'sport = :8081' | grep -oE 'qemu-system-x86",pid=[0-9]+'
echo "V8 supervisor startups $(grep -c 'role=svc_studio' "$log")"
echo "Local Blink startups $(grep -c 'blink starting studio' "$log")"

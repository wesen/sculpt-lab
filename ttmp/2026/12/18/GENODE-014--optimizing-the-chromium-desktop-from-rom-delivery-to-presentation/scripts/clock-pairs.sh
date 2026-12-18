#!/bin/bash
# Use disposable snapshot mode for both the empty and clock-only overlays.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
prefix=$1
base=../desk-budget.img
control="../$prefix-control.qcow2"
trial="../$prefix-clock.qcow2"
test ! -e "$control"
qemu-img create -q -f qcow2 -F raw -b "$(realpath "$base")" "$control"
python3 -B "$here/clock-overlay.py" "$base" "$trial"
bash "$here/cpu-pairs.sh" "$control" "${prefix}_" 2a
bash "$here/cpu-pairs.sh" "$trial" "${prefix}_" 2b 2c
bash "$here/cpu-pairs.sh" "$control" "${prefix}_" 2d

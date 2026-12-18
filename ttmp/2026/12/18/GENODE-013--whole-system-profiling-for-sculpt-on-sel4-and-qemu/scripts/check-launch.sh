#!/bin/bash
# Inspect only the interactive launch arguments, without starting a guest.
set -euo pipefail
cd /home/manuel/code/others/sculpt-lab
dry_launch() {
    bash -c 'function exec { printf "%s\n" "$*"; exit 0; };source "$0"' ./try-web "$@"
}
dry_launch | grep -F -- 'web --window --memfd --image ../desk-hw.img --cpus 2'
dry_launch 1 | grep -F -- 'web --window --memfd --image ../desk-hw.img --cpus 1'
dry_launch --sel4 | grep -F -- 'web --window --memfd --image ../desk-budget.img --cpus 2'
dry_launch --trace 1 | grep -F -- 'web --window --memfd --image ../desk-observed.img --cpus 1'
dry_launch --fast 2 | grep -F -- 'web --window --memfd --image ../desk-grow14.qcow2 --cpus 2'

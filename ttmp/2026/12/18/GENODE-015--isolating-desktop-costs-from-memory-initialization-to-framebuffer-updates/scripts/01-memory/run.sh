#!/bin/bash
# Invoke from lab source, inside tmux. Reversed pairs separate treatment from order.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
rec=$(realpath "$here"/../../../../17/GENODE-010--*/scripts/10-serial)
testimg=$(realpath "$here/../../sources/local/memory8/retype.img")
prefix=${1:?fresh prefix}
capture() {
    flock /tmp/genode15-qemu.lock python3 -B "$rec/profile.py" "$prefix-$1" --early \
        --image "$2" --memfd --sample-ms 50 "${@:3}"
}
page=$(realpath "$here/../../sources/local/memory12/retype.img")
capture demand1 "$testimg"
capture page1 "$page"
capture pre1 "$testimg" --prealloc
capture hw1 ../desk-hw.img
capture hwpre1 ../desk-hw.img --prealloc
capture pre2 "$testimg" --prealloc
capture page2 "$page"
capture demand2 "$testimg"
capture control ../desk-clock-budget.qcow2

#!/bin/bash
# Invoke from sculpt-lab/source inside tmux with a fresh run prefix.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
ticket=$(realpath "$s/../..")
prefix=${1:?supply a fresh prefix}
results=$ticket/sources/local/rpc
mkdir -p "$results"
for k in hw sel4; do
    bash "$s/build.sh" "$k"
    bash "$s/core.sh" "$k"
    bash "$s/build.sh" "$k" -fault
done
bash "$s/build.sh" sel4 -clock
runs=()
for k in hw sel4 sel4 hw hw-fault sel4-fault sel4-clock sel4-clock; do
    tag=$prefix-${#runs[@]}
    flock /tmp/genode15-qemu.lock python3 -B "$s/boot.py" "$k" "$tag"
    runs+=("$k:$tag")
done
python3 -B "$s/summarize.py" "${runs[@]}" > "$results/$prefix.csv"
bash "$s/hashes.sh" > "$results/$prefix.sha256"
cat "$results/$prefix.csv"

#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prev=$(realpath "$here"/../../../17)
prof=$(realpath "$prev"/GENODE-010--*/scripts/10-serial/profile.py)
monitor=$(realpath "$prev"/GENODE-006--*/scripts/04-monitor.py)
for id in native53 libc53;do
    test ! -e "$out/$id.serial"
    tmux new-session -d -s "$id" -c "$PWD" "flock -n /tmp/genode-fleet.lock python3 -B $prof $id --fleet --image $out/$id.img --overlay $out/$id.qcow2 --cpus 2 --ram 12288 --memfd --block-stats > $out/$id.serial 2>&1"
    until grep -q ENTRYCTRL "$out/$id.serial" 2>/dev/null; do
        tmux has-session -t "=$id"
        sleep 1
    done
    grep ENTRYCTRL "$out/$id.serial"
    python3 "$monitor" "$id" quit
    while tmux has-session -t "=$id" 2>/dev/null;do sleep 1;done
done

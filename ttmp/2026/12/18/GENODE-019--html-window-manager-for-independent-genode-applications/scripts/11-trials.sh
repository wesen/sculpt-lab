#!/bin/bash
# Execute in a dedicated tmux session after 10-variants.sh, with a new tag.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
monitor=$(realpath "$here"/../../../17/GENODE-006--*/scripts/04-monitor.py)
run() {
    local variant=$1 name=$2
    shift 2
    test ! -e "../$name.sock"
    test ! -e "$here/../sources/local/$name.serial"
    bash "$here/06-boot.sh" "$name" "/dev/shm/desk19/$variant/atlas.img" </dev/null &
    local boot=$! result=0
    python3 -B "$here/09-replay.py" "$name" "$@" || result=$?
    python3 -B "$monitor" "$name" quit
    wait "$boot" || true
    return "$result"
}
if [[ ${2:-} == recovery ]]; then run recovery "$1recovery" recovery; exit; fi
run pack "$1full"
run css "$1css" css
run recovery "$1recovery" recovery

#!/bin/bash
# Build a diagnostic disk from the private core then run the existing recorded replay.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
replay=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
name=${1:?capture name}
window=${2:-$prior/native55.blink_window}
test -s "$out/grants.img"
test -s "$window"
# Current Fleet staging already includes worker_libc.
bash "$p/02-image.sh" --template "$out/grants.img" --output "$out" "$name" \
  js_service="$prior/heap55.js_service" blink_window="$window" \
  manager=depot/lab/raw/manager/local/service.js fleet=depot/lab/pkg/fleet/local/runtime
python3 -B "$replay" "$name" "$out/$name.img" --hold-stop

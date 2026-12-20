#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
replay=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
name=$1
template=${2:-$prior/fleet55.img}
binary=${3:-$out/$name.blink_window}
bash "$p/02-image.sh" --template "$template" --output "$out" "$name" \
  js_service="$prior/heap55.js_service" blink_window="$binary"
# Replays use a single Fleet operator socket.
flock /tmp/genode-fleet.lock true
python3 -B "$replay" "$name" "$out/$name.img" --hold-stop

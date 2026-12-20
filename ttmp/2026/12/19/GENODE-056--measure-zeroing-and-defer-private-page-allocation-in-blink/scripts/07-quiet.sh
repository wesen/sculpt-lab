#!/bin/bash
# Same controlled Relay operations without per-grant console output.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
replay=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
monitor=$(realpath "$here"/../../../17/GENODE-006--*/scripts/04-monitor.py)
name=quiet56
bash "$p/02-image.sh" --template "$prior/fleet55.img" --output "$out" "$name" \
  js_service="$prior/heap55.js_service" blink_window="$out/probe56.blink_window"
python3 -B "$replay" "$name" "$out/$name.img" --pause
python3 -B "$monitor" --frames "$out" "$name" quit

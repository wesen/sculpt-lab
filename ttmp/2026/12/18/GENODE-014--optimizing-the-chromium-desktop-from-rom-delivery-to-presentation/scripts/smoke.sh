#!/bin/bash
# Verify the development desktop or a specified image. Output captures stay inside GENODE-014.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
old=$(realpath "$here"/../../../17/GENODE-010--*)
monitor=$(realpath "$here"/../../../17/GENODE-006--*/scripts/04-monitor.py)
name=$1
log=$here/../sources/local/$name.log
test ! -e "$log"
test ! -e "../$name.sock"
bash "$old/scripts/03-boot.sh" "${2:-../desk-hw.img}" "$name" "" 2 8192 memfd </dev/null >"$log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
monitor_guest() { python3 -B "$monitor" --frames "$here/../sources/screenshots" "$name" "$@"; }
await_marker() {
    # Match the reference recorder's stuck-guest timeout.
    timeout 300 grep -m1 "$1" < <(tail --pid="$pid" -n +1 -f "$log")
}
await_marker "web_browser content frame"
await_marker "blink Blink first frame"
monitor_guest "sendkey f12" wait:1 "mouse_move -400 -435" wait:1 "mouse_button 1" wait:0.25 "mouse_button 0" wait:1
monitor_guest "shot:$name-ready" "sendkey ctrl-l" wait:1 "text:https://example.org/" wait:1 "shot:$name-address" "sendkey ret"
await_marker 'probe nav=1 timing_ms .*committed=1 error=0 net=0 http=200'
monitor_guest "sendkey f8" wait:2 "shot:$name-page"
grep 'probe nav=1' "$log" | tail -10
monitor_guest quit
wait "$pid" || true
trap - EXIT

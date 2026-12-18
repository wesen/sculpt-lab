#!/bin/bash
# Run from the prepared Genode checkout after both client views have appeared.
set -euo pipefail
ticket=$(dirname "$(dirname "$(realpath "$0")")")
monitor=$(realpath "$ticket"/../../17/GENODE-006--*/scripts/04-monitor.py)
tag=${1:?monitor name}
out=$ticket/sources/local
grep -q 'DESK mounted folio' "$out/$tag.serial"
grep -q 'DESK mounted web' "$out/$tag.serial"
monitor_actions() { python3 -B "$monitor" --frames "$out" "$tag" "$@"; }
# Saturated Sculpt PS/2 acceleration adds 49 px to a movement of 26 or more.
# Reset to the top left, then move 11 * 145 to the Components button.
move=()
for i in {1..14}; do move+=( 'mouse_move -110 -110' wait:0.05 ); done
for i in {1..11}; do move+=( 'mouse_move 96 0' wait:0.08 ); done
click=( 'mouse_button 1' wait:0.13 'mouse_button 0' wait:0.8 )
monitor_actions 'sendkey f12' wait:0.8 "${move[@]}" 'mouse_move 0 9' wait:0.3 "${click[@]}" "shot:$tag-wm"
# Click Web on the right, then filter by the shell's display name.
monitor_actions 'mouse_move 0 78' wait:0.1 'mouse_move 0 78' wait:0.1 'mouse_move 0 78' wait:0.1 'mouse_move 0 78' wait:0.25 \
    "${click[@]}" "shot:$tag-web" text:atlas 'sendkey ret' wait:0.8 "shot:$tag-shell" 'sendkey esc' wait:0.7 "shot:$tag-closed"

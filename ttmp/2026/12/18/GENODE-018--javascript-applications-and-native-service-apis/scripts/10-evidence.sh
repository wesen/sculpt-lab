#!/bin/bash
# Extract application events and screenshots for the generated fixture only.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$here/../sources
local=$out/local
log=$local/$1.serial
grep -E 'notes (usage|restarting|view|restore|attach|save|mounted)|committed bytes=|blink (starting|closing|first frame) notes|DESK (mounted notes|request)|standalone V8' "$log" | tr -d '\r' |
    awk '!/notes usage/ || !seen[$0]++' > "$out/view.log"
python3 -B "$here/07-check.py" "$out/headless.log" "$out/view.log" > "$out/verification.txt"
node "$here/09-capacity.mjs" > "$out/capacity.csv"
# Compare the full width of the paper from below the toolbar to below the
# final line, excluding the mouse pointer resting in the lower blank margin.
for step in open draft saved dirty restored titlebar; do
    cp "$local/$1-$step.png" "$out/notes-$step.png"
    hash=$(convert "$out/notes-$step.png" -crop 800x320+560+251 +repage -format '%#' info:)
    printf '%s %s\n' "$step" "$hash"
    case $step in
        saved) saved=$hash;;
        dirty) test "$hash" != "$saved";;
        restored|titlebar) test "$hash" = "$saved";;
    esac
done >> "$out/verification.txt"
cat "$out/verification.txt"

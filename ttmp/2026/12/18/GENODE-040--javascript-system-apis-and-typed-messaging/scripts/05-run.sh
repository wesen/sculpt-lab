#!/bin/bash
# Serialize operator traffic with the other desktop experiments. Run from the
# Genode source root with the same guest basename used by 036's boot command.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$here/../sources
python3 -B "$here/02-guest.py" "$1" | tee "$out/guest.txt"
python3 -B "$here/04-history.py" "$1" > "$out/history.json"
tail -7 "$out/history.json"
node "$here/03-browser.mjs" | tee "$out/browser.txt"
echo "PASS GENODE-040"

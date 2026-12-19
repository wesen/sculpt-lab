#!/bin/bash
# From the Genode source root, after staging the standard Studio services.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
slop=$(realpath "${1:?path to slop-computer}")
out=$(realpath -m "${2:?working directory for bundled documents}")
studio=$(dirname "$here")
mkdir -p "$out"
node "$here/build.mjs" "$slop" "$out" "${3:-}"
(cd "$studio"/..;node studio/build.mjs studio/relay/dashboard "$out/dashboard.json")
node "$studio/desktop-notes/build.mjs" "$slop" "$out"
cp "$out/notes.html" "$out/desktop_notes.html"
python3 -B "$studio/fleet/stage.py" "$out"

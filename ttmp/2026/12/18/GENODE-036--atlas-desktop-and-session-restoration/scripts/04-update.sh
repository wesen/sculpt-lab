#!/bin/bash
# Derive a new development disk following a JavaScript-only edit.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
local=$(realpath "$here/../sources/local")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
e=repos/gems/experiments
test ! -e "$local/$1.img"
(cd "$e"/desktop_shell/ui;pnpm run check;node ../../workspace/build.mjs Fleet)
"$e"/desktop_shell/stage
python3 -B "$e"/workspace/studio/fleet/stage.py
bash "$here"/../../GENODE-021--*/scripts/03-refresh.sh "$local/desk36" "$1" \
 depot/lab/raw/{manager,fleet}/local/service.js depot/lab/raw/desktop_shell/local/index.html
exec bash "$here/02-boot.sh" desk36 "$1" "$1"

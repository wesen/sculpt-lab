#!/bin/bash
# Stage documents and Fleet, then refresh a derived image, leaving the packed seed intact.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here"/../../../18)
out=$(realpath "$here"/../sources/local)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin"
e=repos/gems/experiments
studio=$e/workspace/studio
slop=/home/manuel/code/wesen/slop-computer
bash "$studio/relay/stage.sh" "$slop" "$out/staged" "${2:-}"
# Only refresh a seed packed with the current shell role and depot routes.
seed=${3:-$out/release.img}
[[ "$seed" = /*.img ]]
bash "$day"/GENODE-021--*/scripts/03-refresh.sh "${seed%.img}" "$1" depot/lab/bin/x86_64/blink_window/local/blink_window depot/lab/raw/{manager,fleet}/local/service.js depot/lab/raw/desktop_shell/local/index.html depot/lab/raw/fleet/local/{relay,relay_preview,desktop_notes}.html

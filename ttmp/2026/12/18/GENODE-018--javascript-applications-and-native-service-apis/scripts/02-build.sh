#!/bin/bash
# Run from sculpt-lab/source with the desktop and standalone V8 outputs.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
atlas=$(realpath "$here"/../../GENODE-019--*/scripts)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
e=repos/gems/experiments
tool/hid check "repos/gems/sculpt/deploy/$1"
(cd "$e/workspace"; pnpm run check; node notes/build.mjs; node notes/test.mjs)
"$e/js_services/build" "$PWD/depot" notes
if [[ $1 == notes ]]; then
    (cd "$e/workspace"; node notes/build.mjs --view)
    bash "$e/workspace/notes/stage"
fi
bash "$atlas/05-pack.sh" "$1"

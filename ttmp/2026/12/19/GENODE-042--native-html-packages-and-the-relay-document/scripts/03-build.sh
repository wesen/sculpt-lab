#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here"/../../../18)
mkdir -p "$here/../sources/local"
local=$(realpath "$here/../sources/local")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/bin"
e=repos/gems/experiments
if [[ ${1:-} != staged ]]; then
    bash "$here/04-frame.sh"
    bash "$day"/GENODE-019--*/scripts/04-build.sh relink
    bash "$day"/GENODE-021--*/scripts/01-build.sh studio stage
fi
(cd "$e"/desktop_shell/ui; pnpm run check && node ../../workspace/build.mjs Fleet)
"$e"/desktop_shell/stage
bash "$e/workspace/studio/relay/stage.sh" /home/manuel/code/wesen/slop-computer "$local/staged"
tool/hid check repos/gems/sculpt/deploy/fleet
dest="$local/${2:-release}.img"
test ! -e "$dest"
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet relay42-build
cp --sparse=always "$day"/GENODE-030--*/sources/local/pack/relay42-build.img "$dest"
sha256sum "$dest"

#!/bin/bash
# Run in the prepared Genode source checkout. Do not replace a live backing disk.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
local=$(dirname "$0")/../sources/local
mkdir -p "$local"
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
if [[ ${1:-} != staged ]]; then
    bash "$day"/GENODE-023--*/scripts/01-window.sh
    bash "$day"/GENODE-021--*/scripts/01-build.sh studio stage
fi
python3 -B repos/gems/experiments/workspace/studio/fleet/stage.py
tool/hid check repos/gems/sculpt/deploy/fleet
# Existing packer selects the GENODE-030 staging tree for the fleet profile.
dest=$(realpath "$local")/${2:-desktop35}.img
test ! -e "$dest"
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet desk35-build
cp --sparse=always "$day"/GENODE-030--*/sources/local/pack/desk35-build.img "$dest"
sha256sum "$dest"

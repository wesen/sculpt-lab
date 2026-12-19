#!/bin/bash
# Regenerate a separate image from packed inputs after an incremental ELF relink.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
logs=$(realpath "$(dirname "$0")/../sources/local")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
test ! -e "$logs/desktop35.img"
cp --sparse=always "$day"/GENODE-030--*/sources/local/pack/desk35-build.img "$logs/packed35.img"
bash "$day"/GENODE-021--*/scripts/03-refresh.sh "$logs/packed35" desktop35 depot/lab/bin/x86_64/blink_window/local/blink_window
tool/check-sculpt-image "$logs/desktop35.img" fleet
sha256sum "$logs/desktop35.img"

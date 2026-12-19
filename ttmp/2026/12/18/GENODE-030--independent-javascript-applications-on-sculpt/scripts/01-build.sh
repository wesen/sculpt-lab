#!/bin/bash
# From a prepared Genode root with the Studio and Atlas prerequisites.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
if [[ ${1:-} != staged ]];then
    bash "$day"/GENODE-028--*/scripts/01-uart.sh
    bash "$day"/GENODE-023--*/scripts/01-window.sh
    bash "$day"/GENODE-021--*/scripts/01-build.sh studio stage
    bash "$day"/GENODE-019--*/scripts/04-build.sh relink
    (cd repos/gems/experiments/desktop_shell/ui && pnpm run check && node ../../workspace/build.mjs Studio)
    repos/gems/experiments/desktop_shell/stage
fi
python3 -B repos/gems/experiments/workspace/studio/fleet/stage.py
tool/hid check repos/gems/sculpt/deploy/fleet
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet

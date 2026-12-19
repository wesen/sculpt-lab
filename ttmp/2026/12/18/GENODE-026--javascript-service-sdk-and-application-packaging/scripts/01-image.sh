#!/bin/bash
# Prepared Genode checkout with existing V8, Blink, SDK and Atlas prerequisites.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
bash "$day"/GENODE-028--*/scripts/01-uart.sh
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
bash "$day"/GENODE-023--*/scripts/01-window.sh
bash "$day"/GENODE-021--*/scripts/01-build.sh studio stage
(cd repos/gems/experiments/desktop_shell/ui && pnpm run check && node ../../workspace/build.mjs Studio)
cp repos/gems/experiments/desktop_shell/ui/dist/index.html depot/lab/raw/desktop_shell/local/
bash "$day"/GENODE-019--*/scripts/05-pack.sh studio

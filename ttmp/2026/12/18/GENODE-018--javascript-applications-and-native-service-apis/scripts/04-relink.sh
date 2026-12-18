#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
atlas=$(realpath "$here"/../../GENODE-019--*/scripts)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
bin=depot/lab/bin/x86_64/blink_window/local
make -j1 -C "$bin.build" BLINK_ROOT="$PWD" CROSS_DEV_PREFIX="$cross"
cp -L "$bin.build/bin/blink_window" "$bin/"
bash "$atlas/04-build.sh" relink
bash "$atlas/04-build.sh" ui
repos/gems/experiments/desktop_shell/stage

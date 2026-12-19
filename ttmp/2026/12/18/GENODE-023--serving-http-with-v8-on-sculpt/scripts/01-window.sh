#!/bin/bash
set -euo pipefail
bin=depot/lab/bin/x86_64/blink_window/local
make -j1 -C "$bin.build" BLINK_ROOT="$PWD" CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
cp -L "$bin.build/bin/blink_window" "$bin/"

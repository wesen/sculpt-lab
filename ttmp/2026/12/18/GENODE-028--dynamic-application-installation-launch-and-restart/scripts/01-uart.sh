#!/bin/bash
# Reuse Genode's pc_uart as a dedicated terminal provider on the second serial port.
set -euo pipefail
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
src=depot/lab/src/studio_serial/local
bin=depot/lab/bin/x86_64/studio_serial/local
pkg=depot/lab/pkg/studio_serial/local
mkdir -p "$src/src/driver" "$pkg"
dest=$src/src/driver/uart
mkdir -p "$dest/spec/x86"
cp repos/os/src/driver/uart/{*.h,*.cc,target.inc} "$dest/"
cp repos/os/src/driver/uart/spec/x86/{target.mk,uart_driver.h} "$dest/spec/x86/"
printf '%s\n' base/2026-10-22 os/2026-10-22 terminal_session/2025-10-12 >"$src/used_apis"
if [[ ! -f "$bin/pc_uart" ]];then
  make -j2 -f tool/depot/mk/build_bin_archive studio_serial/local USER=lab SPEC=x86_64 DEPOT_DIR="$PWD/depot" KEEP_BUILD_DIR=1 CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
fi
test -s "$bin/pc_uart"
echo lab/src/studio_serial/local >"$pkg/archives"
cat >"$pkg/runtime" <<'EOF'
runtime | ram: 2M | caps: 150 | binary: pc_uart
+ requires
  + irq
  + io_port
+ provides
  + terminal
+ content
  + rom pc_uart
+ config
  + policy | label_prefix: application | uart: 1 | baudrate: 115200
-
EOF
tool/hid check "$pkg/runtime"
tool/depot/dependencies lab/pkg/x86_64/studio_serial/local >/dev/null

#!/bin/bash
# Stage only the exact non-diagnostic program verified in the release image.
# Rebuild the local object with ordinary flags after a diagnostic pack.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
bin=depot/lab/bin/x86_64/blink_window/local/blink_window
build=$(dirname "$bin").build
touch repos/gems/experiments/blink/pool/pool.cc
make -j1 -C "$build" BLINK_ROOT="$PWD" \
    CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
# Adding tracing inside #ifdef can change the CRC of the separate debug
# object. Verify all other bytes and install the exact tested file.
python3 - "$out/release52.bin" "$build/bin/blink_window" <<'PY'
import re, subprocess, sys
from pathlib import Path
def compare(path):
    data = bytearray(Path(path).read_bytes())
    sections = subprocess.check_output(["readelf","-SW",path],text=True)
    offset,size = re.search(r'\.gnu_debuglink\s+PROGBITS\s+\w+\s+(\w+)\s+(\w+)',sections).groups()
    end = int(offset,16)+int(size,16)
    data[end-4:end]=bytes(4)
    return data
if compare(sys.argv[1])!=compare(sys.argv[2]):
    raise SystemExit("release binary differs beyond the debug link checksum")
PY
expected=$(cut -d' ' -f1 "$out/release52.program")
test "$(sha256sum "$out/release52.bin"|cut -d' ' -f1)" = "$expected"
grep -Fx "$expected  $bin" "$out/release52-inputs.sha256"
cp -p "$out/release52.bin" "$bin"
sha256sum --check "$out/release52.program"

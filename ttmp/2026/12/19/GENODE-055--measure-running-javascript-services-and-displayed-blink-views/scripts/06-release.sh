#!/bin/bash
# Generate a non-instrumented buffered disk, with the staged worker-specific route.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
grep -q 'worker_libc.lib.so' depot/lab/raw/manager/local/service.js
grep -q 'rom worker_libc.lib.so' depot/lab/pkg/fleet/local/runtime
bash "$p/02-image.sh" --template "$p"/../sources/local/buffer53.img --output "$out" fleet55 \
 manager=depot/lab/raw/manager/local/service.js fleet=depot/lab/pkg/fleet/local/runtime \
 worker_libc=depot/lab/raw/fleet/local/worker_libc.lib.so

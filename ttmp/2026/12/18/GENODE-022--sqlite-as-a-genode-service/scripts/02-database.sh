#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
ipc=$(realpath "$here"/../../GENODE-021--*/scripts)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:$PATH"
mkdir -p "$here/../sources/local"
repos/gems/experiments/services/build database
bash "$ipc/03-refresh.sh" channel "$1" depot/lab/bin/x86_64/records/local/records \
    depot/lab/raw/js_svc_{alpha,beta}/local/service.js
exec bash "$ipc/02-boot.sh" "$1" "$1" "$here/../sources/local/$1.qcow2"

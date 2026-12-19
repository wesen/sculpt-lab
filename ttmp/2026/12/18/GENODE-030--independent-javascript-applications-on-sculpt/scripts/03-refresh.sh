#!/bin/bash
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
python3 -B repos/gems/experiments/workspace/studio/fleet/stage.py
bash "$day"/GENODE-021--*/scripts/03-refresh.sh fleet "$1" depot/lab/raw/{manager,fleet}/local/service.js "${@:2}"

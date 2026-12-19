#!/bin/bash
# Refresh an intermediate image after editing the catalog code during packaging.
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
repos/gems/experiments/workspace/studio/stage "$PWD/depot"
bash "$day"/GENODE-021--*/scripts/03-refresh.sh "$1" "$2" \
  depot/lab/raw/js_svc_{app,http}/local/service.js depot/lab/raw/{js_svc_http,notebook}/local/index.html "${@:3}"

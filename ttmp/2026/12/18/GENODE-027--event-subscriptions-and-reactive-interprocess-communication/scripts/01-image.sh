#!/bin/bash
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
if [[ ${2:-} != staged ]];then
    bash "$day"/GENODE-023--*/scripts/01-window.sh
    bash "$day"/GENODE-021--*/scripts/01-build.sh studio stage
fi
bash "$day"/GENODE-021--*/scripts/03-refresh.sh studio "$1" \
    depot/lab/bin/x86_64/{blink_window/local/blink_window,js_service/local/js_service,records/local/records} \
    depot/lab/raw/js_svc_{app,http}/local/service.js depot/lab/raw/{js_svc_http,notebook}/local/index.html

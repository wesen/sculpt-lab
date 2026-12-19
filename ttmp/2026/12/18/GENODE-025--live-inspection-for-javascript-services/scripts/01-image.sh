#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
shared=$(realpath "$here"/../../GENODE-021--*/scripts)
if [[ ${2:-} != staged ]]; then bash "$shared/01-build.sh" notebook stage; fi
bash "$shared/03-refresh.sh" notebook "$1" depot/lab/bin/x86_64/{records/local/records,js_service/local/js_service} \
    depot/lab/raw/js_svc_{app,http}/local/service.js depot/lab/raw/{js_svc_http,notebook}/local/index.html

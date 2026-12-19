#!/bin/bash
# From the prepared Genode tree, derive a named test image without changing the baseline.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
refresh=$(realpath "$here"/../../GENODE-021--*/scripts/03-refresh.sh)
ui=repos/gems/experiments/workspace
(cd "$ui"; pnpm run check; node build.mjs Notebook)
for role in js_svc_http notebook; do
    cp "$ui/dist/notebook.html" "depot/lab/raw/$role/local/index.html"
done
cmp depot/lab/raw/{js_svc_http,notebook}/local/index.html
sha256sum "$ui/dist/notebook.html"
bash "$refresh" notebook "$1" depot/lab/raw/{js_svc_http,notebook}/local/index.html "${@:2}"

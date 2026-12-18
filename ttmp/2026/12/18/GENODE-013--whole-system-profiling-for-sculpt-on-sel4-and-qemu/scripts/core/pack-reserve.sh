#!/bin/bash
# Run in the prepared Genode source root, with no other builds or edits in progress.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dir=$(realpath "$here"/../../../../17/GENODE-010--*/scripts/10-serial)
image=${1:-../desk-reserve.img}
test ! -e "$image"
file=repos/gems/src/app/sculpt_manager/deploy.h
git diff --quiet HEAD -- "$file" || { echo "Local changes in $file" >&2; exit 1; }
git apply "$here/reset.patch"
trap 'git apply -R "$here/reset.patch"' EXIT
hook=quota.inc
if [[ ${2:-} == --caps ]]; then hook=caps.inc; fi
bash "$dir/pack-quiet.sh" "${3:-$here/$hook}" "$image" | tee "$here/../../sources/reserve-build.log"
grep -q 'Reserved 416M' "$here/../../sources/reserve-build.log"

#!/bin/bash
# Use the prepared Genode checkout as cwd. Only the verified image and manifest persist.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
obs=$(realpath "$here"/../../GENODE-013--*/scripts/core)
out=${1:-../desk-hw.img}
test ! -e "$out" && test ! -e "$out.sha256" || { echo "Choose a fresh output path" >&2; exit 1; }
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
sha256sum --quiet -c ../desk-budget.img.sha256
git diff --quiet HEAD -- repos/gems/src/app/sculpt_manager/deploy.h
stage=$(mktemp -d /dev/shm/desktop-hw.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/build" "$stage/tool"
cp -a build/hw "$stage/build/"
cp tool/{pack-sculpt-image,check-sculpt-image} "$stage/tool/"
ln -s "$PWD/depot" "$stage/depot"
ln -s "$PWD/build/boot" "$PWD/build/utils" "$stage/build/"
# Reuse the desktop's startup budgets without injecting the private seL4 core.
printf 'set desktop_hw 1\nsource {%s/caps.inc}\n' "$obs" >"$stage/hw.inc"
if [[ -n ${2:-} ]]; then printf 'source {%s}\n' "$(realpath "$2")" >> "$stage/hw.inc"; fi
printf '\nRUN_OPT += --include %s/hw.inc\n' "$stage" >>"$stage/build/hw/etc/build.conf"
git apply "$obs/reset.patch"
trap 'git apply -R "$obs/reset.patch"; rm -rf -- "$stage"' EXIT
"$stage/tool/pack-sculpt-image" desktop hw desktop.img
cmp ../desk-budget.img.sha256 "$stage/desktop.img.sha256"
cp --sparse=always "$stage/desktop.img" "$out"
cmp "$stage/desktop.img" "$out"
cp "$stage/desktop.img.sha256" "$out.sha256"
echo "Verified base-hw desktop at $out"

#!/bin/bash
# From the source checkout, with GENODE-010 desktop packages and all four builds staged.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
obs=$(realpath "$here"/../../GENODE-013--*/scripts/core)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
profile=atlas
stage=/dev/shm/desk19/pack
case ${1:-} in
  fleet) profile=fleet;stage=$(realpath "$here"/../../GENODE-030--*/sources/local)/pack;;
  notes|notes-test) profile=$1; stage=/dev/shm/genode18;;
  channel|notebook|studio) profile=$1; stage=/dev/shm/genode21;;
  '') repos/gems/experiments/desktop_shell/stage;;
  *) stage=/dev/shm/desk19/variant; repos/gems/experiments/desktop_shell/stage;;
esac
mkdir -p "$stage/build" "$stage/tool"
if [[ ! -d $stage/build/hw ]]; then
    cp -a build/hw "$stage/build/"
    ln -s "$PWD/depot" "$stage/depot"
    ln -s "$PWD/build/boot" "$PWD/build/utils" "$stage/build/"
fi
cp tool/{pack-sculpt-image,check-sculpt-image} "$stage/tool/"
# Existing 416 MiB reservation plus 130 MiB for the distinct shell ELF,
# its local assets and the additional native programs. Round up to a 32 MiB boundary.
sed 's/416M/576M/g' "$obs/quota.inc" > "$stage/quota.inc"
printf 'set desktop_hw 1\nset reserve_caps 1\nsource {%s/quota.inc}\n' "$stage" >"$stage/hw.inc"
if [[ $profile == atlas && $# == 1 ]]; then cat "$1" >> "$stage/hw.inc"; fi
sed 's/MAKE += -j4/MAKE += -j1/' build/hw/etc/build.conf >"$stage/build/hw/etc/build.conf"
printf '\nRUN_OPT += --include %s/hw.inc\n' "$stage" >>"$stage/build/hw/etc/build.conf"
git diff --quiet HEAD -- repos/gems/src/app/sculpt_manager/deploy.h
sed 's/416\*1024/576*1024/' "$obs/reset.patch" > "$stage/reset.patch"
git apply "$stage/reset.patch"
trap 'git apply -R "$stage/reset.patch"' EXIT
"$stage/tool/pack-sculpt-image" "$profile" hw "${2:-$profile}.img"
echo "$profile readback verified"

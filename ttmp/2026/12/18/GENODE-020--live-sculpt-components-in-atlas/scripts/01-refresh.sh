#!/bin/bash
# Run in the prepared Genode checkout after 019's relink, UI build and pack.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
prior=$(realpath "$here"/../../GENODE-019--*/scripts)
stage=/dev/shm/desk19
tag=${1:?fresh monitor name}
test ! -e "../$tag.sock"
repos/gems/experiments/desktop_shell/stage
bash "$prior/07-refresh.sh" depot/lab/raw/desktop_shell/local/index.html
mv "$stage/updated.img" "$stage/$tag.img"
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
exec flock /tmp/genode15-qemu.lock bash "$boot" "$stage/$tag.img" "$tag" '' 2 8192 memfd > "$here/../sources/local/$tag.serial" 2>&1

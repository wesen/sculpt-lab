#!/bin/bash
# Reuse the prepared application bundle. Full engine rebuilds stay in GENODE-042.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
day=$(realpath "$here/../../../18")
name=${1:-shared}
[[ $name =~ ^[a-zA-Z0-9_-]+$ && ! -e "$out/$name.img" ]]
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin"
bash "$day"/GENODE-023--*/scripts/01-window.sh
repos/gems/experiments/desktop_shell/stage
bash "$day"/GENODE-019--*/scripts/05-pack.sh fleet "fleet49-$name"
cp --sparse=always "$day"/GENODE-030--*/sources/local/pack/fleet49-"$name".img "$out/$name.img"
sha256sum "$out/$name.img"

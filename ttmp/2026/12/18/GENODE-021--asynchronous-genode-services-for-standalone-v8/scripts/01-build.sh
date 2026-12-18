#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
atlas=$(realpath "$here"/../../GENODE-019--*/scripts)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
tool/hid check "repos/gems/sculpt/deploy/$1"
repos/gems/experiments/services/build "$1"
if [[ ${2:-} != stage ]]; then bash "$atlas/05-pack.sh" "$1"; fi

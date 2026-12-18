#!/bin/bash
# Invoke the symlink from the lab root. F12 switches away from Sculpt's control GUI.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
here=$(dirname "$(realpath "$0")")
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
cd "$lab/source"
test -s ../atlas-hw.img
exec tmux -L sculpt-web new-session -s atlas -- bash "$boot" ../atlas-hw.img atlas "" 2 8192 memfd "" gtk

#!/bin/bash
# Install as sculpt-lab/try-notes alongside notes-hw.img. Use F12 to show Atlas.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
here=$(dirname "$(realpath "$0")")
boot=$(realpath "$here"/../../../17/GENODE-010--*/scripts/03-boot.sh)
cd "$lab/source"
test -s ../notes-hw.img
exec tmux -L sculpt-web new-session -s notes -- bash "$boot" ../notes-hw.img notes "" 2 8192 memfd "" gtk

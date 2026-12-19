#!/bin/bash
# Same writable overlay, new QEMU process. Run after the documented first-boot checks.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
logs=$here/../sources/local
test -e "$logs/demo35.qcow2"
test ! -e "$logs/first.serial"
python3 -B "$here/06-input.py" desk35 quit
while tmux has-session -t =desk35 2>/dev/null;do sleep 1;done
mv "$logs/desk35.serial" "$logs/first.serial"
tmux new-session -d -s desk35 "bash '$here/02-boot.sh' desk35 demo35"
python3 -uB "$here/05-replay.py" desk35 recover
python3 -B "$here/06-input.py" desk35 'sendkey f12' wait:2 shot:recovered

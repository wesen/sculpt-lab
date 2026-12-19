#!/bin/bash
# From the source checkout with port 8082 free and a new overlay.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
logs=$here/../sources/local
test -s "$logs/desktop35.img"
test ! -e "$logs/demo35.qcow2"
tmux new-session -d -s desk35 "bash '$here/02-boot.sh' desk35 demo35"
python3 -uB "$here/05-replay.py" desk35 initial
python3 -B "$here/06-input.py" desk35 'sendkey f12' wait:1
# Atlas placement on the launcher's 1920x1080 screen, with the initial window order.
python3 -B "$here/06-input.py" desk35 click:875:355 wait:1 shot:console-stage click:475:511 wait:1 shot:deployed
python3 -B "$here/06-input.py" desk35 click:1659:332 click:1352:467 'text:Garden journal' click:1343:516 'text:Winter light in the greenhouse' wait:4 shot:writing
python3 -uB "$here/05-replay.py" desk35 verify

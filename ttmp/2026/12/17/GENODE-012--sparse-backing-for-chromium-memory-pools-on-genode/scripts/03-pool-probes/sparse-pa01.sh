#!/bin/bash
cd /home/manuel/code/others/sculpt-lab/source
export PATH=/home/manuel/code/others/sculpt-lab/source/build/venv/bin:/home/manuel/code/others/sculpt-lab/source/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.local/bin:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin
set -e -o pipefail
python3 -B /home/manuel/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12/17/GENODE-006--blink-in-a-native-genode-window/scripts/06-allocator.py --sparse
nm -u build/blink-link/sparse/{earlier,fresh}.o | grep genode_pa_

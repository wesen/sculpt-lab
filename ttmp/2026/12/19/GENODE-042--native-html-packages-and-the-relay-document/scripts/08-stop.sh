#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
studio=repos/gems/experiments/workspace/studio
if test -S ../desk42.operator.ctl;then
    "$studio/studio" --socket ../desk42.operator.ctl call vault lock null
fi
python3 -B "$here/06-input.py" desk42 quit

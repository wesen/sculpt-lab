#!/bin/bash
# Smoke-test an interactive seed and its own overlay, without touching desktop.qcow2.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
s=$(realpath "$here"/../../GENODE-042--*/scripts)
test -s "$out/shared.img"
test ! -e "$out/shared.desktop.qcow2"
bash "$s/07-launch.sh" fixture none "$out/shared.img"
trap 'bash "$s/08-stop.sh"' EXIT
test -s "$out/shared.desktop.qcow2"
qemu-img info -U "$out/shared.desktop.qcow2" | grep -F "backing file: $out/shared.img"
repos/gems/experiments/workspace/studio/studio --socket ../desk42.operator.ctl list |
    python3 -c 'import sys,json; assert any(p["id"]=="relay" and p["state"]=="ready" for p in json.load(sys.stdin))'
echo 'PASS fixture boot, private overlay and Relay'

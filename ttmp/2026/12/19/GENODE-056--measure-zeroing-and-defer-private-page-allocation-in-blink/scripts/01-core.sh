#!/bin/bash
# Build the existing grant core in a separate directory with one local timing hook.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
test ! -e "$out/grants.img"
sed -e "s|^here=.*|here=$here|" \
    -e "/^make -j/i python3 $here/02-clock.py $out/core/trace-base/src/core/ram_dataspace_factory.cc" \
    "$p/04-core.sh" > "$out/core.sh"
grep -q '02-clock.py' "$out/core.sh"
bash "$out/core.sh"
grep -aq 'ZERO56 ' "$out/core/bin/core-hw-pc.a"
sed -e "s|^here=.*|here=$here|" -e 's/grants53/grants56/g' "$p/05-grants.sh" > "$out/pack-core.sh"
bash "$out/pack-core.sh"

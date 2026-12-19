#!/bin/bash
# Build a clean GENODE-053 trial with either presentation policy.
# Uses the existing GENODE-052 release image and never installs into it.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out="$here/../sources/local"
mkdir -p "$out"
id=${1:?new recording name}
[[ $id =~ ^[a-zA-Z0-9]+$ && ! -e "$out/$id.img" ]]
case "${2:?buffered or direct}" in
  buffered) worker=; draw=-DFLEET_TRIM;;
  direct) worker=-DFLEET_TRIM; draw="-DFLEET_TRIM -DFLEET_DIRECT_PAINT";;
  *) exit 1;;
esac
python3 -B "$here/03-unwind.py" "$out/$id.ld"
for name in js_service blink_window; do
    flags=$worker
    if [[ $name == blink_window ]]; then flags=$draw; fi
    bash "$here/01-build.sh" "$id" "$name" "CC_OPT_main=$flags" LD_SCRIPT_DYN="$out/$id.ld"
    if [[ $flags == *FLEET_TRIM* ]];then
        readelf -W --dyn-syms "$out/$id.$name" | grep ' malloc_conf$'
    fi
done
bash "$here/02-image.sh" "$id" js_service="$out/$id.js_service" blink_window="$out/$id.blink_window"

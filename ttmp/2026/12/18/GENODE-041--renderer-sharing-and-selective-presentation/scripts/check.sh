#!/bin/bash
# Invoke from the Genode source checkout.
set -euo pipefail
s=$(dirname "$0")
build="$s/../sources/local"
blink=repos/gems/experiments/blink
mkdir -p "$build"
compile() { g++ -std=c++20 -O2 -Wall -Wextra -Werror "$@"; }
compile -I "$blink/src/app/blink_window" "$s/display.cc" -o "$build/display"
"$build/display"
# Include the production pool unchanged, substituting only its Genode dependencies.
for header in base/{attached_dataspace,env,mutex} pd_session/client region_map/client rm_session/connection util/{bit_array,reconstructible,string}; do
    mkdir -p "$build/mock/$(dirname "$header")"
    touch "$build/mock/$header.h"
done
for mode in default window; do
    flags=()
    if [[ $mode == window ]]; then flags+=(-DBLINK_WINDOW_POOL); fi
    compile -I "$build/mock" -I "$blink/pool" "${flags[@]}" "$s/pool.cc" -o "$build/$mode"
    "$build/$mode"
done

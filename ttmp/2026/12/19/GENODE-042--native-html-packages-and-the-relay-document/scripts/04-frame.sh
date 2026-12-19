#!/bin/bash
# Recompile just the Genode adapter in the existing, prepared GN output.
# The original GN archive is thin. Preserve the rest of its object graph.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here"/../../../18)
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/usr/bin:/bin"
(
  cd build/blink/out
  obj=obj/third_party/blink/genode
  file "$obj/libdocument.a" | grep 'thin archive'
  command=$(ninja -t commands "$obj/document/document.o" | tail -n1)
  [[ "$command" == *"../tree/third_party/blink/genode/document.cc"* ]]
  bash -ec "$command"
  ar s "$obj/libdocument.a"
)
bash "$day"/GENODE-023--*/scripts/01-window.sh

#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
p=$(realpath "$here"/../../GENODE-053--*/scripts)
prior=$(realpath "$here"/../../GENODE-055--*/sources/local)
layout=$(realpath "$here"/../../GENODE-056--*/sources/local/tables.ld)
name=$1
flags="-DFLEET_HEAP -DFLEET_TRIM -DFLEET_CAPACITY -DFLEET_NATIVE -DFLEET_PAGED_TABLES"
doc="$prior/libdocument.a"
case "${2:-control}" in
 control) token="PAGER56 ";;
 request) flags+=" -DFLEET_OWNER"; doc="$out/libdocument.a";token="REQUEST59 ";;
 data) flags+=" -DFLEET_RECLAIM -DFLEET_DATA";doc="$out/gin.a";token="DATA59 ";;
 fine) flags+=" -DFLEET_RECLAIM -DFLEET_FINE_PA";token="RET59 ";;
 both) flags+=" -DFLEET_RECLAIM -DFLEET_DATA -DFLEET_FINE_PA -DFLEET_RECLAIM_TEST"
       doc="$out/gin.a";token="CHECK59 PASS";;
 pressure|auto)
    flags+=" -DFLEET_RECLAIM -DFLEET_FINE_PA -DFLEET_PRESSURE"
    if [[ $2 == auto ]]; then flags+=" -DFLEET_PRESSURE_REPLAY"; fi
    doc="$out/pressure.a";token="PRESS59 ";;
 *) echo "expected control, request, data, fine, both, pressure or auto" >&2;exit 1;;
esac
pool=repos/gems/experiments/blink/pool/pool.cc
touch "$pool"
trap 'touch "$pool"' EXIT
bash "$p/01-build.sh" --output "$out" "$name" blink_window LD_SCRIPT_DYN="$layout" \
  DOCUMENT="$doc" "CC_OPT_main=$flags"
grep -aq "$token" "$out/$name.blink_window"

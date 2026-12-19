#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
if [[ $1 == --output ]];then out=$(realpath "$2");shift 2;fi
name=$1
app=$2
shift 2
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin"
case "$app" in
js_service) src=js_services;;
blink_window) src=blink;;
*) exit 1;;
esac
build=depot/lab/bin/x86_64/$app/local.build
touch "repos/gems/experiments/$src/src/app/$app/main.cc"
make -j2 -C "$build" SERVICE_ROOT="$PWD" BLINK_ROOT="$PWD" \
 CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" "$@"
cp -L "$build/bin/$app" "$out/$name.$app"
# The next standard make must drop any diagnostic flags.
touch "repos/gems/experiments/$src/src/app/$app/main.cc"

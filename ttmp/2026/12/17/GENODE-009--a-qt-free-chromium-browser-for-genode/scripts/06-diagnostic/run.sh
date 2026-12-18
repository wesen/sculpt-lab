#!/bin/bash
# From the Genode source root, after Step 2 generated build/headless-lab/out.
# GENODE-006's scripts/06-allocator.py supplies the qualified earlier.o.
# The only output tree is build/headless-lab. Run in tmux with stdout and
# stderr captured under this ticket's sources/ directory.
set -euo pipefail
here=$(dirname "$(realpath -e "$0")")
lab=$PWD/build/headless-lab
early=$lab/early
legacy=$PWD/depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64
python=$PWD/build/venv/bin/python3
export PYTHONDONTWRITEBYTECODE=1
test -s "$lab/out/build.ninja"
test -s "$legacy/QtWebEngineCore_objects.rsp"
test -s "$PWD/build/blink-link/allocation/earlier.o"
mkdir -p "$early"
bash "$here/snapshot.sh"
if [[ ! "$here/extras.list" -ef "$early/extras.list" ]]; then
    cp "$here/extras.list" "$early/"
fi
# Inspect the captured graph without building or touching its Ninja database.
before=$(stat --format='%s %y' "$legacy/.ninja_log")
ninja -C "$legacy" -t commands -s obj/headless/headless_non_renderer/headless_browser_impl.o > "$early/headless.flags"
nice -n 19 ninja -C "$legacy" -t commands -s \
    obj/content/browser/browser/browser_accessibility_manager.o \
    obj/content/public/browser/browser_sources/browser_sources_jumbo_1.o \
    obj/components/viz/service/service/service_jumbo_7.o \
    obj/components/viz/service/service/skia_output_surface_impl_on_gpu.o \
    obj/ui/base/base/resource_bundle.o > "$early/platform.flags"
nice -n 19 "$python" -B "$here/legacy_matrix.py" "$legacy" "$lab"
nice -n 19 ninja -C "$lab/out" -j1 gen/headless/lib/browser/protocol/protocol.h
for step in assets origin_trials native_sources; do
    nice -n 19 "$python" -B "$here/$step.py"
done
mapfile -t extras < "$early/extras.list"
nice -n 19 "$python" -B "$here/compile.py" compile
nice -n 19 "$python" -B "$here/compile.py" compile "${extras[@]}"
nice -n 19 "$python" -B "$here/link.py"
"$python" -B "$here/../03-browser-package.py" \
    --app "$early/snapshot/repos/gems/experiments/web_browser" --depot "$early/browser-depot"
after=$(stat --format='%s %y' "$legacy/.ninja_log")
test "$before" = "$after"
printf 'Recorded .ninja_log size and modification time remained %s\n' "$after"

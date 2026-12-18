#!/bin/bash
# Run in the Genode source root after run.sh. Perform this build in tmux.
# Use --frames for the subsequent Viz frame-sink build. Both variants use
# the same NSS probe. The standalone packages and clean GN graph stay intact.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
early=$PWD/build/headless-lab/early
python=$PWD/build/venv/bin/python3
legacy=$PWD/depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64
test -f "$early/browser.rsp"
before=$(stat --format='%s %y' "$legacy/.ninja_log")
bash "$here/snapshot.sh" --desktop
variant=--desktop
label=wb03
host=desktop
probe_args=()
if [[ ${1-} == --frames ]]; then
    variant=--frames
    label=wb04
    host=frames
    probe_args=(--frames)
    bash "$here/snapshot.sh" --frames
fi
ninja -C "$legacy" -t commands -s obj/crypto/crypto/nss_util.o > "$early/nss.flags"
"$python" -B "$here/desktop.py" "${probe_args[@]}"
"$python" -B "$here/compile.py" syntax gen/desktop/nss_api.cc
"$python" -B "$here/compile.py" compile gen/"$host"/browser.cc gen/desktop/toolbar.cc gen/desktop/nss_util.cc
"$python" -B "$here/link.py" "$variant"
"$python" -B "$here/../03-browser-package.py" \
    --app "$early/$label-snapshot/repos/gems/experiments/web_browser" --depot "$early/$label-depot"
binary=$early/$label-depot/lab/bin/x86_64/web_browser/local/web_browser
LC_ALL=C grep -aoE 'web_browser NSS roots_(before|after)=[^[:cntrl:]]+' "$binary"
"$python" -B "$here/root_store.py" "$binary"
after=$(stat --format='%s %y' "$legacy/.ninja_log")
test "$before" = "$after"
printf 'Recorded .ninja_log size and modification time remained %s\n' "$after"

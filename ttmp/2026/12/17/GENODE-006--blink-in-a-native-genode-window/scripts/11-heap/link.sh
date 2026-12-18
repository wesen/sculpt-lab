#!/bin/bash
# Use the recorded wb04 link inputs. Replace only the renderer client in that
# binary and the main document translation unit in the paired local window.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$here/../../sources/local/heap
early=$PWD/build/headless-lab/early
app=$early/wb04-snapshot/repos/gems/experiments/web_browser
depot=$early/heap-depot
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
test -s "$work/observer.o"
test -s "$work/document.o"
python3 - "$early" "$work" <<'PY'
from pathlib import Path
import sys

early, work = map(Path, sys.argv[1:])
original = early / "obj/headless/lib/renderer/headless_content_renderer_client.cc.o"
lines = (early / "browser-wb04.rsp").read_text().splitlines()
assert lines.count(str(original)) == 1
lines[lines.index(str(original))] = str(work.resolve() / "observer.o")
(work / "browser.rsp").write_text("\n".join(lines) + "\n")
PY

"$app/publisher" "$depot"
make -j1 -f tool/depot/mk/build_bin_archive web_browser/local \
    USER=lab SPEC=x86_64 DEPOT_DIR="$depot" CROSS_DEV_PREFIX="$cross" \
    BROWSER_ARCHIVE="$work/browser.rsp" \
    EXT_OBJECTS="-Wl,--no-whole-archive -Wl,-S -Wl,--no-keep-memory -Wl,--gc-sections -Wl,@$work/browser.rsp"
browser=$depot/lab/bin/x86_64/web_browser/local/web_browser
"$app/stage" "$early" "$browser" "$depot"
bash "$here/../07-relink.sh" "$work/document.o"
panel=depot/lab/bin/x86_64/blink_window/local.build/bin/blink_window
for file in "$browser" "$panel"; do
    LC_ALL=C grep -aq 'main_heap event=' "$file"
    sha256sum "$file"
done

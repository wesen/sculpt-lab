#!/bin/bash
# Relink the existing private wb04 response file and the main-heap observer.
# Run this after compiling the observer and browser probe in the Genode tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
memory=$(cd "$here"/../../../GENODE-006--* && pwd)
work=$here/../../sources/local/observed
early=$PWD/build/headless-lab/early
app=$early/wb04-snapshot/repos/gems/experiments/web_browser
depot=$early/observed-depot
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
mkdir -p "$work"
python3 - "$early" "$memory" "$work" <<'PY'
from pathlib import Path
import sys
early, memory, work = map(Path, sys.argv[1:])
lines = (early / "browser-wb04.rsp").read_text().splitlines()
for source, target in [
    ("gen/frames/browser.cc.o", early / "obj/gen/frames/wb04_probe.cc.o"),
    ("headless/lib/renderer/headless_content_renderer_client.cc.o",
     memory / "sources/local/heap/observer.o")
]:
    original = str(early / "obj" / source)
    assert lines.count(original) == 1 and target.is_file()
    lines[lines.index(original)] = str(target.resolve())
(work / "browser.rsp").write_text("\n".join(lines)+"\n")
PY
"$app/publisher" "$depot"
make -j1 -f tool/depot/mk/build_bin_archive web_browser/local \
    USER=lab SPEC=x86_64 DEPOT_DIR="$depot" CROSS_DEV_PREFIX="$cross" \
    BROWSER_ARCHIVE="$work/browser.rsp" \
    EXT_OBJECTS="-Wl,--no-whole-archive -Wl,-S -Wl,--no-keep-memory -Wl,--gc-sections -Wl,@$work/browser.rsp"
browser=$depot/lab/bin/x86_64/web_browser/local/web_browser
LC_ALL=C grep -aq 'layout %u requested' "$browser"
LC_ALL=C grep -aq 'main_heap event=' "$browser"
sha256sum "$browser"
bash "$memory/scripts/11-heap/pack.sh" "${1:?new desktop image}" "$browser"

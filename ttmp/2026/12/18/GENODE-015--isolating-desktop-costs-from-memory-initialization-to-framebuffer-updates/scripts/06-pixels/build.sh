#!/bin/bash
# Execute from the prepared source checkout. Use a new RAM-backed directory.
set -euo pipefail
s=$(realpath "$(dirname "$0")")
h=$(realpath "$s/../..")
old=$(realpath "$h"/../GENODE-014--*)
rsp=$(realpath "$h"/../../17/GENODE-010--*/sources/local/observed/browser.rsp)
wt=${1:?RAM-backed scratch path}
[[ $wt == /dev/shm/* && -d $wt ]]
app=build/headless-lab/early/wb04-snapshot/repos/gems/experiments/web_browser
depot=$wt/depot
src=$depot/lab/src/web_browser/local
mkdir -p "$depot/lab/src/web_browser"
cp -a "$app" "$src"
ln -s "$PWD/depot/cproc/api" "$depot/lab/api"
cp "$old/scripts/damage.h" "$src/gn/"
cp "$s/probe.inc" "$src/gn/"
python3 - "$src/src/app/web_browser/main.cc" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text().replace('#include "browser_api.h"', '#include "browser_api.h"\n#include <cstdlib>\n#include "damage.h"')
assert s.count('    static void present(') == 1
s=s.replace('    static void present(', '#include "probe.inc"\n\n    static void present(')
s=s.replace('                if (key == Input::BTN_LEFT) send(E::Down);', '''
                if (key == Input::KEY_F9 || key == Input::KEY_F10) {
                    win.selective = key == Input::KEY_F10;
                    win.invalid = true;
                    Genode::log("PXL mode ", win.selective ? 1 : 0);
                    return;
                }
                if (key == Input::KEY_F7) { win.replay(); return; }
                if (key == Input::BTN_LEFT) send(E::Down);''')
s=s.replace('                if (key == Input::BTN_LEFT) send(E::Up);', '''
                if (key == Input::KEY_F9 || key == Input::KEY_F10 || key == Input::KEY_F7) return;
                if (key == Input::BTN_LEFT) send(E::Up);''')
a = s.index('        for (unsigned i = 0; i < height; ++i)')
b = s.index('\n    }', a)
s=s[:a]+'''        if (top) {
            win.paint(dst,src,width,height,stride,top,"live");
            return;
        }
'''+s[a:]
assert 'win.replay()' in s
p.write_text(s)
PY
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
make -j1 -f tool/depot/mk/build_bin_archive web_browser/local \
  USER=lab SPEC=x86_64 DEPOT_DIR="$depot" CROSS_DEV_PREFIX="$cross" \
  BROWSER_ARCHIVE="$rsp" \
  EXT_OBJECTS="-Wl,--no-whole-archive -Wl,-S -Wl,--no-keep-memory -Wl,--gc-sections -Wl,@$rsp"
bin=$depot/lab/bin/x86_64/web_browser/local/web_browser
grep -aq 'PXL replay done' "$bin"
sha256sum "$bin"
bash "$s/package.sh" "$wt"

#!/bin/bash
# Requires an intact "run.sh" build in the same source root. Keep wb01's
# response file and package available for debugging and comparison.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
early=$PWD/build/headless-lab/early
python=$PWD/build/venv/bin/python3
test -f "$early/browser.rsp"
test -e "$early/browser-depot/lab/bin/x86_64/web_browser/local/web_browser"
bash "$here/snapshot.sh"
nice -n 19 "$python" -B "$here/startup.py"
nice -n 19 "$python" -B "$here/compile.py" compile \
    gen/startup/browser.cc gen/startup/headless_content_main_delegate.cc
"$python" -B "$here/link.py" --startup
"$python" -B "$here/../03-browser-package.py" \
    --app "$early/snapshot/repos/gems/experiments/web_browser" --depot "$early/wb02-depot"
sha256sum "$early/wb02-depot/lab/bin/x86_64/web_browser/local/web_browser"

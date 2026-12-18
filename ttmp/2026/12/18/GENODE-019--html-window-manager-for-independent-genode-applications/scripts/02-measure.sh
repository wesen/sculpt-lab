#!/bin/bash
# A local layout test. It has no network resources or guest dependency.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
profile=$(mktemp -d)
trap 'rm -rf -- "$profile"' EXIT
google-chrome --headless --disable-gpu --disable-background-networking \
  --user-data-dir="$profile" --window-size=900,640 --force-device-scale-factor=1 \
  --dump-dom "file://$here/01-rectangles.html" > "$profile/page"
python3 - "$profile/page" "$@" <<'PY'
from pathlib import Path
import sys
out = Path(sys.argv[1]).read_text().split('<pre id="result">',1)[1].split('</pre>',1)[0]
if not out.startswith('state,') or not out.endswith('0'):
    raise SystemExit('incomplete host probe')
print(out)
if len(sys.argv) == 3:
    import re
    values = re.search(r'data-slot="([0-9,]+)"', Path(sys.argv[1]).read_text())[1]
    sw, sh, x, y, w, h = map(int, values.split(","))
    assert x > 0 and y > 0 and x + w < sw and y + h < sh
    Path(sys.argv[2]).write_text(f"constexpr int SW={sw}, SH={sh}, X={x}, Y={y}, W={w}, H={h}, DX=W/3, DY=H/4, INK=0x275387, PAPER=0xf3f2ee;\n")
PY

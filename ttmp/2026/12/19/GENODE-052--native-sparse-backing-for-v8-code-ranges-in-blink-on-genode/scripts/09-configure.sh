#!/bin/bash
# Regenerate the tracked Chromium overlay with the existing browser configuration.
set -euo pipefail
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/bin"
python3 repos/gems/experiments/blink/configure.py --browser
ninja -C build/blink/out -n third_party/blink/genode:document

#!/bin/bash
# Seed a dedicated npm cache from the vendored Chromium lock. Do not run hooks.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
cd "$here/../sources/local/work"
node=depot/cproc/src/qt6_webengine/2026-10-27-a/src/lib/qt6_webengine/src/3rdparty/chromium/third_party/node
mkdir -p build/npm-downloads
cp "$node"/{package,package-lock}.json build/npm-downloads/
cd build/npm-downloads
python3 - <<'PY'
import json
p = json.load(open('package-lock.json'))['packages']
urls = [v for v in p.values() if v.get('resolved')]
assert urls and all(v['resolved'].startswith('https://registry.npmjs.org/') and v['integrity'] for v in urls)
print(len(urls), 'integrity-pinned registry entries')
PY
env -i HOME="$(realpath ../home)" PATH=/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/bin:/bin \
    npm ci --ignore-scripts --no-bin-links --no-audit --no-fund --prefer-offline

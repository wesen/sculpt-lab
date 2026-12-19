#!/bin/bash
set -euo pipefail
day=$(realpath "$(dirname "$0")/../..")
out=$(dirname "$0")/../sources/local
mkdir -p "$out"
g++ -std=c++20 -Irepos/gems/experiments/services/include -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$day"/GENODE-030--*/scripts/80-storage.cc "$day"/GENODE-022--*/sources/local/sqlite3.o -lm -o "$out/check-storage"
"$out/check-storage" "$(mktemp -d "$out/db-XXXXXXXX")/notes.db"
python3 -B repos/gems/experiments/workspace/studio/fleet/stage.py
node "$day"/GENODE-030--*/scripts/04-host.mjs
(cd repos/gems/experiments/workspace && pnpm run check)

#!/bin/bash
# Run from sculpt-lab/source with the Slop checkout as the first argument.
set -eu
scripts=$(cd "$(dirname "$0")" && pwd)
build="$scripts/../sources/local"
mkdir -p "$build"
g++ -std=c++20 -Wall -Wconversion -Werror -Irepos/gems/experiments/services/include \
  -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$scripts/01-records.cc" \
  "$scripts"/../../../18/GENODE-022--*/sources/local/sqlite3.o -lm -o "$build/records"
node "$scripts/03-store.mjs" "$1" "$build/records" "$(mktemp -d "$build/storage.XXXXXX")"

#!/bin/bash
# Run in sculpt-lab/source with the Slop checkout as the argument.
set -eu
scripts=$(cd "$(dirname "$0")" && pwd)
build="$scripts/../sources/local"
shared=$(cd "$scripts"/../../GENODE-043--*/scripts && pwd)
mkdir -p "$build"
node repos/gems/experiments/workspace/studio/desktop-notes/build.mjs "$1" "$build/prepared"
g++ -std=c++20 -Wall -Wconversion -Werror -Irepos/gems/experiments/services/include \
  -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$shared/01-records.cc" \
  "$scripts"/../../../18/GENODE-022--*/sources/local/sqlite3.o -lm -o "$build/records"
node "$scripts/01-notes.mjs" "$shared" "$build/records" "$(mktemp -d "$build/notes.XXXXXX")" "$build/prepared"

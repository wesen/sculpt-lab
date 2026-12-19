#!/bin/bash
# From the Genode source root, supply the same sqlite3.o as GENODE-030.
set -eu
scripts=$(cd "$(dirname "$0")" && pwd)
build="$scripts/../sources/local"
mkdir -p "$build"
for test in "$scripts"/../../GENODE-030--*/scripts/80-storage.cc "$scripts"/01-documents.cc; do
    exe="$build/$(basename "$test" .cc)"
    g++ -std=c++20 -Wall -Wconversion -Werror -Irepos/gems/experiments/services/include \
        -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$test" \
        "$scripts"/../../GENODE-022--*/sources/local/sqlite3.o -lm -o "$exe"
    dir=$(mktemp -d "$build/native.XXXXXX")
    case "$test" in *80-storage.cc) dir="$dir/notes.db";; esac
    "$exe" "$dir"
done

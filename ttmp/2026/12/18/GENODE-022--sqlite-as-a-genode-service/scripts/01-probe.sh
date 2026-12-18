#!/bin/bash
# Compile the same SQLite amalgamation as the guest, then test the required features.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$here/../sources/local
mkdir -p "$work"
sqlite=build/native-v8/chromium/third_party/sqlite/src/amalgamation
gcc -O1 -DSQLITE_OMIT_WINDOWFUNC -DSQLITE_ENABLE_FTS5 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION -c "$sqlite/sqlite3.c" -o "$work/sqlite3.o"
gcc -I"$sqlite" "$here/probe.c" "$work/sqlite3.o" -lm -o "$work/probe"
"$work/probe"

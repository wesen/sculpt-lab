#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$here/../sources/local
g++ -std=c++20 -Irepos/gems/experiments/services/include -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$here/03-model.cc" "$work/sqlite3.o" -lm -o "$work/model"
"$work/model" <<'EOF'
{"op":"check"}
{"op":"list"}
{"op":"create","title":"Sailor's journal","folder":"Sea","body":"quiet blue"}
{"op":"save","id":1,"revision":1,"title":"Sailor's journal","folder":"Sea","body":"quiet green"}
{"op":"save","id":1,"revision":1,"title":"Sailor's journal","folder":"Sea","body":"stale"}
{"op":"search","q":"quiet green"}
{"op":"search","q":"quiet blue"}
{"op":"check"}
EOF

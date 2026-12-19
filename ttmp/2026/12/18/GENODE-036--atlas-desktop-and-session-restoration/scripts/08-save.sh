#!/bin/bash
# Start after GENODE-038/scripts/01-editor.py in a clean 1920x1080 Fleet session.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here/../..")
logs=$(realpath "$here/../sources/local")
studio=repos/gems/experiments/workspace/studio/studio
op(){ "$studio" --socket "../$1.operator" "${@:2}"; }
op "$1" inspect dev_counter >"$logs/counter-before.json"
python3 -B "$day"/GENODE-039--*/scripts/03-guest.py "$1" initial
python3 -B "$day"/GENODE-040--*/scripts/02-guest.py "$1"
python3 -B "$here/05-exercise.py" "$1" exit
# Second exit must stop the pair. The installed Web package still needs Tasks.
op "$1" exit tasks
until op "$1" list | python3 -c 'import sys,json;sys.exit(not any(a["id"]=="tasks" and a["state"]=="stopped" for a in json.load(sys.stdin)))';do sleep 1;done
if op "$1" uninstall tasks >"$logs/removal.txt";then exit 1;fi
grep 'required by web' "$logs/removal.txt"
op "$1" start web
python3 -B "$here/05-exercise.py" "$1" recover
# Wait for Tasks to repaint before minimizing the new window.
until grep -q 'Studio view tasks instance=11 ' "$logs/$1.serial"; do sleep 1; done
python3 -B "$here/06-input.py" "$1" click:1752:156 click:53:20 click:303:80 click:115:172 click:132:248 click:92:327 wait:0.6 shot:workspace 'sendkey esc'
grep 'session saved' "$logs/$1.serial"
echo 'PASS saved all applications. Shut down, preserve serial and boot with the same overlay.'

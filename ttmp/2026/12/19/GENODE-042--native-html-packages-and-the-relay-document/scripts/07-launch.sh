#!/bin/bash
# Start from the prepared Genode checkout. No model traffic by default.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
studio=repos/gems/experiments/workspace/studio
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin"
case "${1:-fixture}" in
    fixture) flags='--fixture' ;;
    live) flags="--pi $(command -v pi) --allow lunaroute,bling"; command -v pi >/dev/null ;;
    *) echo "usage: bash $0 [fixture|live] [gtk|none] [image.img]" >&2;exit 1;;
esac
display=${2:-gtk}
[[ "$display" == none || "$display" == gtk ]]
if [[ $# -ge 3 ]]; then
    seed=$(realpath "$3")
else
    # Give the slab-worker desktop a fresh overlay. Never rebase a user's disk.
    seed=$(realpath "$here"/../../GENODE-055--*/sources/local/fleet55.img)
fi
[[ -s "$seed" && "$seed" == *.img ]]
# Preserve the original desktop disk. Every other seed gets a sibling overlay.
overlay="${seed%.img}.desktop"
logs=$(dirname "$overlay")
if [[ "$seed" == "$out/release.img" ]];then overlay="$out/desktop";fi
for name in desk42 link42;do
    if tmux has-session -t "=$name" 2>/dev/null; then echo "$name already running";exit 1;fi
done
umask 077
socket=../desk42.operator
op(){ "$studio/studio" --socket "$socket" "$@"; }
# Reuse the 300 s guard from the GENODE-019 guest replay, including cold disk startup.
await_guest(){
    local end=$((SECONDS+300)) session=$1
    shift
    until "$@";do
        if ((SECONDS>=end)) || ! tmux has-session -t "=$session" 2>/dev/null;then
            echo "Inspect $logs/$session.serial" >&2
            return 1
        fi
        sleep 1
    done
}
tmux new-session -d -s desk42 -c "$PWD" -- bash "$here/02-boot.sh" desk42 "$overlay" "${seed%.img}" "$display"
await_guest desk42 test -S "$socket"
await_guest desk42 grep -aq 'Fleet ready packages=' "$logs/desk42.serial"
catalog=$(op list)
install(){
    if ! python3 -c 'import json,sys;sys.exit(not any(a["id"]==sys.argv[1] for a in json.load(sys.stdin)))' "$1" <<<"$catalog";then
        op install "$2"
    fi
}
install vault "$studio/relay/vault"
install relay "$studio/relay"
install desktop_notes "$out/staged/desktop-notes"
for id in tasks monitor notebook indexer files;do install "$id" "$studio/apps/$id";done
start_app(){
    if op list | python3 -c 'import json,sys;sys.exit(not any(a["id"]==sys.argv[1] and a["state"]=="stopped" for a in json.load(sys.stdin)))' "$1";then
        op start "$1"
    fi
}
start_app vault
tmux new-session -d -s link42 -c "$PWD" -- bash -c 'log=$1;shift;exec "$@" >"$log" 2>&1' \
    bridge "$logs/link42.serial" node "$studio/relay/host/bridge.mjs" --socket "$socket" $flags
socket=$socket.ctl
await_guest link42 test -S "$socket"
start_app relay
python3 -B "$here/06-input.py" desk42 'sendkey f12'
await_guest desk42 grep -aq 'blink Relay ready' "$logs/desk42.serial"
echo "Relay running in ${1:-fixture} mode. Atlas Quick note opens Desktop Notes."
echo "Operator: $studio/studio --socket $socket list"
echo "Stop: bash $here/08-stop.sh"

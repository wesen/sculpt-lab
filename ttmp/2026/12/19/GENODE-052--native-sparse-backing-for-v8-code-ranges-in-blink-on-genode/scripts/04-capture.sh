#!/bin/bash
# Use the existing SQLite recorder and the same held-stop protocol as GENODE-051.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prev=$(realpath "$here"/../../GENODE-049--*/scripts)
name=${1:?recording}
image=${2:-$name}
[[ $name =~ ^[a-zA-Z0-9_-]+$ && ! -e "$out/$name-residency.csv" ]]
test -f "$out/$image.img"
python3 -B "$prev/07-resident.py" "$name" > "$out/$name-residency.csv" &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT
python3 -B "$prev/01-replay.py" "$name" "$out/$image.img" --hold-stop
wait "$sampler"
trap - EXIT
echo "PASS $name complete"

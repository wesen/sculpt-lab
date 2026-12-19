#!/bin/bash
# Run from the Genode tree, with a unique recorder name. Use the normal Fleet fixture.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
prev=$(realpath "$here"/../../GENODE-049--*/scripts)
name=${1:?recording name}
variant=${2:-stack}
[[ "$variant" == stack || "$variant" == half || "$variant" == flame ]]
test -f "$out/$variant.img"
[[ $name =~ ^[a-zA-Z0-9_-]+$ && ! -e "$out/$name-residency.csv" ]]
python3 -B "$prev/07-resident.py" "$name" > "$out/$name-residency.csv" &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT
python3 -B "$prev/01-replay.py" "$name" "$out/$variant.img" --hold-stop
wait "$sampler"
trap - EXIT
echo "PASS $name complete"

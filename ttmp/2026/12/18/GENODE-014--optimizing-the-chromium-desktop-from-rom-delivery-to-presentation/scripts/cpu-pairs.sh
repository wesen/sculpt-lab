#!/bin/bash
# Launch from the lab source root, in tmux. Keep timed runs sequential.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
recorder=$(realpath "$here"/../../../17/GENODE-010--*/scripts/10-serial/profile.py)
image=$1
prefix=$2
shift 2
for spec in "$@"; do
    python3 -B "$recorder" "$prefix$spec" --image "$image" --memfd --cpus "${spec:0:1}" || echo "Incomplete $spec"
done

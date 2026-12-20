#!/bin/bash
# Fetch only completed fixture databases into the ignored local work directory.
set -euo pipefail
dir=${1:?directory on uu}
[[ $dir =~ ^/tmp/sculpt59\.[[:alnum:]]+$ ]]
here=$(dirname "$(realpath "$0")")
dest=$here/../sources/local/uu
mkdir -p "$dest"
ssh -o BatchMode=yes uu "cd $dir && test \"\$(tail -1 replay.log)\" = PASS &&
   cd 17/GENODE-010--*/sources/local/serial &&
   tar -czf - uuslab59d.db uujem59d.db uujem59b.db uuslab59b.db" | tar -xzf - -C "$dest"
python3 -B "$here"/18-hosts.py

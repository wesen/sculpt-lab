#!/bin/bash
# ELF entry points for the two checked images. Run from sculpt-lab/source in tmux.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
a=$(realpath "$s/../sources")
bash "$s/03-fetch-archive.sh" >&2
echo "06c55e5254f274466f930e0fc7fb3585e106f73489d49943a72702f3aa57259a  ../sculpt-26-10.img" | sha256sum --check --quiet
for i in 1 2 3; do
    p=${1:?prefix}$i
    python3 -B "$s/menu.py" "$p-nova" ../sculpt-21-10.img 8192 --sample-from-launch --entry 202cb6
    python3 -B "$s/menu.py" "$p-hw" ../sculpt-26-10.img 8192 --sample-from-launch --entry 200078
done | tee "$a/$1.jsonl"

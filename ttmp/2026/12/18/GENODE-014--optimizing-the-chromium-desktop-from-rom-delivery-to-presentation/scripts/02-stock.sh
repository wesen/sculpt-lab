#!/bin/bash
# Run from sculpt-lab/source, inside tmux. Supply a fresh capture prefix.
set -euo pipefail
s=$(dirname "$(realpath "$0")")
a=$(realpath "$s/../sources")
echo "06c55e5254f274466f930e0fc7fb3585e106f73489d49943a72702f3aa57259a  ../sculpt-26-10.img" | sha256sum --check --quiet
run_menu() {
    python3 -B "$s/menu.py" "$1-$2" "../$3.img" "$4" --cpus "$5" --recipe "$6" --sample-from-launch
}
for i in 1 2 3; do
    p=${1:?prefix}$i
    run_menu "$p" lab sculpt-26-10 8192 2 lab
    run_menu "$p" one sculpt-26-10 8192 1 lab
    run_menu "$p" upstream sculpt-26-10 1024 1 upstream
    run_menu "$p" hw source-hw 8192 2 lab
    run_menu "$p" sel4 source-sel4 8192 2 lab
done | tee "$a/$1.jsonl"

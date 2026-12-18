#!/bin/bash
# Reproduce the aggregate receipts from this lab's named captures.
set -euo pipefail
cd "$(dirname "$0")/.."
data=$(realpath ../../17/GENODE-010--*/sources/local/serial)
python3 -B scripts/phases.py budget01 budget02 cpu14_{1a,2a,2b,1b} > sources/cpu.csv
python3 -B scripts/phases.py rom14_2a rom14_2b time14_2a time14_2b rom14_2c > sources/probe.csv
python3 -B scripts/phases.py --transfers rom14_2a rom14_2c time14_2a time14_2b >sources/transfers.csv
python3 -B scripts/phases.py pair14_2{a,b,c,d} > sources/kernel.csv
python3 -B scripts/phases.py grow14_2{a,b,c,d} > sources/ceiling.csv
for name in rom14_2{a,b,c} time14_2{a,b} pair14_2{a,b,c,d} grow14_2{a,b,c,d}; do
    sqlite3 -readonly "$data/$name.db" "select '$name',line,ok from events cross join finished where mark='cpu'"
done >sources/status.txt
for name in pair14_2{a,b,c,d} grow14_2{a,b,c,d}; do
    sqlite3 -readonly "$data/$name.db" "select '$name',count(*) from events where instr(line,'child \"depot_rom\" requests resources')"
done >sources/requests.txt
for name in test14 verify14guest growweb14; do
    echo "$name"
    grep -E 'web_browser content frame|Blink first frame|probe nav=1 timing_ms|child "depot_rom" requests resources' "sources/local/$name.log" | tr -d '\r'
done > sources/interactive.txt

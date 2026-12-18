#!/bin/bash
# Replay the recorded local series. No raw browser content leaves the lab.
set -euo pipefail
cd "$(dirname "$0")/.."
debug=(map01 map02 quota01 quota02 reserve01 reserve02 budget01 budget02)
python3 -B scripts/summarize.py demand01 pre01 memfd01 phases01 host01 host02 host03 host04 "${debug[@]}" >sources/boot-comparison.csv
data=$(realpath ../../17/GENODE-010--*/sources/local/serial)
for name in "${debug[@]}"; do
    echo "$name"
    sqlite3 -readonly "$data/$name.db" "
        select id,us,line from events
        where line like '%PERF map=%' or line like '%_alloc_and_map failed%'
        or line like '%child \"depot_rom\" requests resources:%' or mark='browser_frame'
        order by id"
done > sources/mapping-evidence.txt

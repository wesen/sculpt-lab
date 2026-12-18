#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
for opt in O2 O3; do
    g++ -std=c++20 -Wall -Wextra -Werror "-$opt" scripts/present.cc -o sources/local/present-$opt
    sources/local/present-$opt > "sources/present-$opt.csv"
done

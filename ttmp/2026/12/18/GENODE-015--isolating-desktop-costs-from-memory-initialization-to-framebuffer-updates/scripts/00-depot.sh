#!/bin/bash
set -euo pipefail
# Compare the received vendor archives to the unpacked depot files.
vendor=../genode-26.10
for pkg in "$vendor"/public/cproc/src/*/*.tar.xz; do
    name=$(basename "$(dirname "$pkg")")
    echo "Checking $name"
    tar -C "$vendor/depot/cproc/src/$name" --compare -f "$pkg" || echo "Differences or error for $name"
done

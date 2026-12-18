#!/bin/bash
# Run in the prepared Genode checkout after image assembly.
set -euo pipefail
cmp ../source-duo-{sel4,hw}.img.sha256
sha256sum --quiet -c ../source-duo-hw.img.sha256
grep -F 'depot/lab/bin/x86_64/html_window/local/html_window' ../source-duo-hw.img.sha256
grep -F 'libQt6WebEngineCore.lib.so' ../source-duo-hw.img.sha256
for role in alpha beta; do
    if [[ $role == alpha ]]; then start=41; step=1; else start=100; step=10; fi
    dir=depot/lab/raw/html_$role/local
    grep -Fx "+ arg $role" "$dir/html_window.config"
    grep -Fx "<h1>Counter $role</h1>" "$dir/index.html"
    grep -Fx "<output id=\"count\">$start</output>" "$dir/index.html"
    grep -F "<input type=\"number\" value=\"$step\"" "$dir/index.html"
    grep -Fx "lab/raw/html_$role/local" "depot/lab/pkg/html_$role/local/archives"
done
sha256sum ../source-duo-{sel4,hw}.img

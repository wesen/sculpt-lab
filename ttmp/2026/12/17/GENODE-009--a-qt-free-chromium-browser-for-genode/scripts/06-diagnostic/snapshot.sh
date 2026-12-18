#!/bin/bash
# Freeze only the Genode program, its own headers, packaging and fonts config.
# The team can now develop the independent browser while this old-ABI link runs.
set -euo pipefail
commit=734ea30aadafd7b0a44e48c2f84f2a1cd091a137
snap=$PWD/build/headless-lab/early/snapshot
if [[ ${1-} == --desktop ]]; then
    commit=cb4f7ebface7c4f0b2e1bd5e1a8c2cf27f27db4a
    snap=$PWD/build/headless-lab/early/wb03-snapshot
elif [[ ${1-} == --frames ]]; then
    commit=fd838476d3088d3f2521dd732dc6593144372bd5
    snap=$PWD/build/headless-lab/early/wb04-snapshot
fi
app=repos/gems/experiments/web_browser
if [[ ! -d "$snap" ]]; then
    mkdir -p "$snap/depot/cproc"
    git archive "$commit" -- "$app" repos/gems/experiments/blink/raw/fonts.conf |
        tar -x -C "$snap"
    ln -sT "$PWD/depot/cproc/api" "$snap/depot/cproc/api"
    ln -sT "$snap/$app/gn" "$snap/genode_browser"
    printf '%s\n' "$commit" > "$snap/revision"
fi
test "$(cat "$snap/revision")" = "$commit"
test -x "$snap/$app/stage"
test -f "$snap/genode_browser/browser.cc"
test -f "$snap/repos/gems/experiments/blink/raw/fonts.conf"
test "$snap/depot/cproc/api" -ef "$PWD/depot/cproc/api"

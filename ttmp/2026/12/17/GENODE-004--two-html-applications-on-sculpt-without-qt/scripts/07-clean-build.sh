#!/bin/bash
# Run once from the prepared Genode checkout. Build only the application and its
# host tools in a fresh tree. No Qt SDK, prior GN output or target binaries.
set -euo pipefail
ticket=$(cd "$(dirname "$0")/.." && pwd)
dest=$PWD/build/native-clean
mkdir "$dest"
mkdir -p "$dest/repos/gems/experiments/html_window/raw"
cp -a tool "$dest/"
cp -a repos/base "$dest/repos/"
cp -a repos/gems/experiments/native_html "$dest/repos/gems/experiments/"
for input in counters.inc raw/index.html; do
    cp "repos/gems/experiments/html_window/$input" "$dest/repos/gems/experiments/html_window/$input"
done

share_source() {
    test -d "$1"
    mkdir -p "$dest/$(dirname "$1")"
    ln -s "$PWD/$1" "$dest/$1"
}
share_source build/utils
share_source build/litehtml
while read -r api; do
    share_source "depot/cproc/api/$api"
done <repos/gems/experiments/native_html/used_apis
share_source depot/genodelabs/src/vfs_ttf/2026-10-22
share_source depot/genodelabs/pkg/window_layouter/2026-10-26
share_source depot/genodelabs/raw/window_layouter/2026-04-16
vendor=depot/cproc/src/qt6_webengine/2026-10-27-a/src/lib/qt6_webengine/src/3rdparty
share_source "$vendor/gn"
share_source "$vendor/chromium"

cd "$dest"
test ! -e build/tool
test ! -e depot/cproc/bin
./repos/gems/experiments/native_html/build
node "$ticket/scripts/02-page.mjs"
python3 "$ticket/scripts/06-audit-v8.py"

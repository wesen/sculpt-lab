#!/bin/bash
# Static checks on the standalone web-browser PC profile. Run at the Genode root.
set -euo pipefail
ticket=$(cd "$(dirname "$0")/.." && pwd)
app=repos/gems/experiments/web_browser
s=repos/gems/sculpt
preset=$s/deploy/web_browser
schema=repos/gems/src/app/depot_deploy
check_schema() {
    tool/hid check --hsd-dir "$schema" --schema "$schema/$1.hsd" "$2"
}
expect_value() {
    local actual
    actual=$(tool/hid get "$2" "$1")
    if [[ $actual != "$3" ]]; then
        echo "$1 $2 returned $actual, expected $3" >&2
        exit 1
    fi
    printf '%s -> %s\n' "$2" "$actual"
}
grep -qx 'deploy: web_browser' "$s/web-browser-pc.sculpt"
grep -qx 'presets: empty web_browser' "$s/web-browser-pc.sculpt"
check_schema deploy "$preset"
check_schema pkg_runtime "$app/pkg/runtime"
declare -a packages=(sculpt sculpt_drivers-pc)
for opt in $(tool/hid get 'deploy | + option | : name' "$preset"); do
    path=$s/option/$opt
    if [[ -f $path-pc ]]; then path=$path-pc; fi
    check_schema option "$path"
    echo "Option accepted $path"
    while IFS= read -r name; do
        if [[ -n $name ]]; then packages+=("$name"); fi
    done < <(tool/hid get 'option | + child | : pkg' "$path")
done
node='deploy | + child browser'
expect_value "$preset" "$node | : pkg" lab/pkg/web_browser/local
expect_value "$app/pkg/runtime" 'runtime | : binary' web_browser
expect_value "$app/pkg/runtime" 'runtime | : config' web_browser.config
expect_value "$preset" "$node | + connect | + gui | + child | : name" wm
expect_value "$preset" "$node | + connect | + rtc | + child | : name" system_clock
expect_value "$preset" "$node | + connect | + nic | + child | : name" network
tool/hid subnodes "$node | + connect | + rm" "$preset" | grep -qx '+ parent'
expect_value "$s/option/board-pc" 'option | + child nic | : binary' pc_nic
expect_value "$s/option/board-pc" 'option | + child nic | : enabled' yes
expect_value "$s/option/board-pc" 'option | + child nic | + connect | + uplink | + child | : name' network
expect_value "$s/option/sculpt" 'option | + child network | : binary' nic_router
expect_value "$s/network/default" 'config | + domain default | + dhcp-server | : dns_config_from' uplink
expect_value "$app/raw/web_browser.config" 'config | + vfs | + dir socket | + lwip | : dhcp' yes
expect_value "$app/raw/web_browser.config" 'config | + libc | : socket' /socket
roots=$ticket/sources/roots
diff -u <(printf '%s\n' "${packages[@]}" | sort -u) \
        <(awk -F/ '$1 == "genodelabs" && $2 == "pkg" {print $4}' "$roots" | sort -u)
grep -qx 'lab/pkg/x86_64/web_browser/local' "$roots"
grep '^genodelabs/' "$roots" | xargs tool/depot/dependencies >/dev/null
echo 'Base PC packages resolved. This check does not require the browser binary.'

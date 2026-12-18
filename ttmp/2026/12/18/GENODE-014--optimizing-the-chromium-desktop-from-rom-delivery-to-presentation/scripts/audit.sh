#!/bin/bash
# Run from the prepared Genode source tree. Emit compiler evidence without debug paths.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath "$here"/../../GENODE-013--*/sources/local/core/var/libcache/kernel-sel4-pc)
response=$(realpath "$here"/../../../17/GENODE-010--*/sources/local/observed/browser.rsp)
manifest=../desk-budget.img.sha256
for file in build/js-services/depot/lab/bin/x86_64/js_service/local.build/bin/js_service \
            depot/lab/bin/x86_64/blink_window/local.build/bin/blink_window \
            build/headless-lab/early/observed-depot/lab/bin/x86_64/web_browser/local/web_browser; do
    digest=$(sha256sum "$file" | cut -d' ' -f1)
    grep -Fx "$digest  depot/lab/bin/x86_64/${file##*/}/local/${file##*/}" "$manifest"
done
cmp "$kernel/kernel.elf.strip" build/x86_64/var/run/sculpt_image/boot/sel4
sha256sum build/x86_64/var/run/sculpt_image/boot/sel4
echo "Kernel effective flags in command order"
ninja -C "$kernel" -t commands kernel.elf |grep ' -c .*kernel_all.c$' |grep -oE -- '-O[0-3gs]|-DNDEBUG'
echo "Service V8 target commands"
ninja -C build/native-v8/out -t commands obj/v8/libv8_monolith.a |
    grep ' -c .* -o obj/v8/' |grep -oE -- '-O[0123gs] |V8_LITE_MODE|V8_JITLESS' |sort|uniq -c |sed "s/ *$//"
producer() {
    echo "${1##*/}"
    readelf --debug-dump=info "$1" 2>/dev/null |awk '/DW_AT_producer/ && !seen++ {sub(/^.*\): /,"");v=substr($0,1,108);sub(/ *$/,"",v);print v} END {if (!seen) exit 1}'
}
producer build/js-services/depot/lab/bin/x86_64/js_service/local.build/app/js_service/main.o
producer depot/lab/bin/x86_64/blink_window/local.build/app/blink_window/main.o
producer build/x86_64/app/sculpt_manager/main.o
for unit in /obj/v8/v8_base_without_compiler/api.o /obj/net/dns/dns/address_info.o /obj/third_party/blink/renderer/core/inspector/generated/generated_jumbo_1.o; do
    producer "$(grep -m1 -F "$unit" "$response")"
done
awk '/qt6_webengine/{legacy++} /early\/obj/{early++} END {print NR,"inputs,",legacy,"Chromium tree,",early,"private headless"}' "$response"

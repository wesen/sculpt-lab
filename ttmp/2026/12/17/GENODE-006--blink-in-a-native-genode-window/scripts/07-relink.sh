#!/bin/bash
# Isolate a one-object experiment from the earlier archive and the primary build.
# A direct definition prevents ld from selecting the original archive member.
set -euo pipefail
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
work=$PWD/build/blink-link
objects=("$work"/{allocation/earlier.o,platform_list.o,constructor_list.o,client_native_pixmap_factory_headless.o,experiment.a})
if [[ -n ${1:-} ]]; then objects=("$1" "${objects[@]}"); fi
out=depot/lab/bin/x86_64/blink_window/local
make -C "$out.build" -j1 BLINK_ROOT="$PWD" CROSS_DEV_PREFIX="$cross" \
    BLINK="$work" DOCUMENT="${objects[*]}" \
    EXT_OBJECTS="-Wl,--no-whole-archive -Wl,-S ${objects[*]}"
readelf -d "$out.build/bin/blink_window" | grep NEEDED
sha256sum "$out.build/bin/blink_window"
objdump -d -C --disassemble='partition_alloc::internal::SystemAllocPagesInternal(unsigned long, unsigned long, partition_alloc::PageAccessibilityConfiguration, partition_alloc::PageTag, int)' "$out.build/app/blink_window/blink_window" | grep 0x1d001002

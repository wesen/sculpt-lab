#!/bin/bash
# Inspect only allocator-related dynamic imports of the staged Fleet programs.
# A symbol here establishes a link dependency, not a measurement of call traffic.
set -euo pipefail
for app in blink_window desktop_shell js_service records; do
    binary="depot/lab/bin/x86_64/$app/local/$app"
    sha256sum "$binary"
    readelf --wide --dyn-syms "$binary" |
        awk '$7 == "UND" {print $8}' |
        LC_ALL=C sort -u |
        grep -E '^(aligned_alloc|valloc|mmap|munmap|mlock|mprotect|mremap|brk|sbrk|memalign|calloc|malloc|malloc_usable_size|realloc|free|posix_memalign|madvise|_Znwm|_ZdlPv|_Znam|_ZdaPv)$' |
        xargs
done

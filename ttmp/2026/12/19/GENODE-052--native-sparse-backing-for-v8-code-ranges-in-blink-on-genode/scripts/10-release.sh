#!/bin/bash
# From the Genode root, after 09-configure.sh. Rebuild only the Gin target on
# the existing GN graph, following the thin-archive procedure in GENODE-042.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/bin:/usr/local/bin:/usr/bin:/bin"
(
    cd build/blink/out
    archive=obj/third_party/blink/genode/libdocument.a
    file "$archive" | grep 'thin archive'
    grep -q 'Genode_code::reserve' ../tree/gin/v8_platform_page_allocator.cc
    ninja -j2 obj/gin/gin/v8_platform_page_allocator.o
    nm -C obj/gin/gin/v8_platform_page_allocator.o |grep ' U Genode_code::'
    ar s "$archive"
)
bash "$here/01-build.sh" release release52
bash "$here/04-capture.sh" release52

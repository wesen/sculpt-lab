#!/bin/bash
# Use the same manager slot and library package as js_service. No Fleet actions.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
old=depot/lab/bin/x86_64/js_service/local.build
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/sbin:/sbin:/usr/local/bin:/usr/bin:/bin"
for type in native libc;do
    build="$out/$type"
    repo="$build/repo"
    app="$repo/src/app/js_service"
    mkdir -p "$app" "$build/etc"
    ln -sf "$PWD/tool/builddir/build.mk" "$build/Makefile"
    cp "$old/etc/"*.conf "$build/etc/"
    sed -i "s|^REPOSITORIES := .*|REPOSITORIES := $repo|" "$build/etc/build.conf"
    cat > "$app/target.mk" <<'EOF'
TARGET = js_service
LIBS = base
SRC_CC = main.cc
EOF
    if [[ $type == libc ]]; then
        echo 'LIBS += libc libm stdcxx' >> "$app/target.mk"
        echo 'CC_OPT += -DWITH_LIBC' >> "$app/target.mk"
    fi
    cp "$here/entry.cc" "$app/main.cc"
    make -j2 -C "$build" CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
    bash "$here/02-image.sh" "${type}53" js_service="$build/bin/js_service"
done

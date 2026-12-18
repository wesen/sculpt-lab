#!/bin/bash
set -euo pipefail
x=$PWD/repos/gems/experiments/desktop_shell
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
b=/dev/shm/desk19/native
mkdir -p /dev/shm/desk19
case "$1" in
  wm)
    if [[ ! -e $b/Makefile ]]; then ./tool/create_builddir x86_64 BUILD_DIR="$b"; fi
    sed 's/MAKE += -j4/MAKE += -j1/' build/hw/etc/build.conf > "$b/etc/build.conf"
    echo "REPOSITORIES += $x/sketch" >> "$b/etc/build.conf"
    make -C "$b" -j1 server/wm app/sketch KERNEL=hw BOARD=pc CROSS_DEV_PREFIX="$cross"
    mkdir -p depot/lab/bin/x86_64/html_wm/local
    cp -L "$b/bin/wm" depot/lab/bin/x86_64/html_wm/local/wm
    mkdir -p depot/lab/bin/x86_64/sketch/local
    cp -L "$b/bin/sketch" depot/lab/bin/x86_64/sketch/local/sketch
    ;;
  relink)
    bin=depot/lab/bin/x86_64/desktop_shell/local
    make -j1 -C "$bin.build" BLINK_ROOT="$PWD" CROSS_DEV_PREFIX="$cross"
    cp -L "$bin.build/bin/desktop_shell" "$bin/"
    ;;
  host)
    mkdir -p depot/lab/src/desktop_shell
    test -e depot/lab/src/desktop_shell/local || ln -s "$x" depot/lab/src/desktop_shell/local
    make -j1 -f tool/depot/mk/build_bin_archive desktop_shell/local \
      USER=lab SPEC=x86_64 DEPOT_DIR="$PWD/depot" KEEP_BUILD_DIR=1 \
      BLINK_ROOT="$PWD" CROSS_DEV_PREFIX="$cross"
    ;;
  ui) (cd "$x/ui"; pnpm install --offline --frozen-lockfile; pnpm run build);;
esac

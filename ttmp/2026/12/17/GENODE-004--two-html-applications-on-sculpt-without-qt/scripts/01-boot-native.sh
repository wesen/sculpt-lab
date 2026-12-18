#!/bin/bash
# Run from the Genode checkout after ./tool/build-sculpt-source "$ticket/sources" native.
set -euo pipefail
kernel=$1
case "$kernel" in hw) cpus=2 ;; sel4) cpus=1 ;; *) exit 1 ;; esac
ticket=$(cd "$(dirname "$0")/.." && pwd)
image="$(pwd)/../source-native-$kernel.img"
test -s "$image"
session="native-$kernel"
cd ..
tmux -L sculpt-lab new-session -d -s "$session" \
    "set -o pipefail; qemu-system-x86_64 -machine q35,accel=kvm -cpu host \
    -smp $cpus -m 8192 -vga none -device VGA,xres=1024,yres=768 \
    -drive file='$image',format=raw,snapshot=on -nic user,model=e1000 \
    -serial stdio -display none -monitor unix:$session.sock,server=on,wait=off \
    2>&1 | tee '$ticket/sources/$session.log'"
echo "Monitor from the Genode checkout with socat - UNIX-CONNECT:../$session.sock"

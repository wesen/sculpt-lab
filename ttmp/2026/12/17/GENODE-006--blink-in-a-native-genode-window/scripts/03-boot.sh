#!/bin/bash
# Boot in the Genode worktree. A named qcow2 overlay also permits a cold boot.
set -euo pipefail
image=$1
name=$2
test -s "$image"
test ! -e "../$name.sock"
drive="file=$image,format=raw,snapshot=on"
if [[ -n ${3:-} ]]; then
    if [[ ! -f $3 ]]; then
        qemu-img create -f qcow2 -F raw -b "$(realpath "$image")" "$3"
    fi
    drive="file=$3,format=qcow2"
fi
exec qemu-system-x86_64 -machine q35,accel=kvm -cpu host \
    -smp 1 -m 8192 -vga none -device VGA,xres=1024,yres=768 \
    -drive "$drive" -nic user,model=e1000 \
    -serial stdio -display none -monitor unix:../"$name".sock,server=on,wait=off

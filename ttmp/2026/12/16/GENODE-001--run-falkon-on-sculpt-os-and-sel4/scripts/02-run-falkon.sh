#!/bin/bash
set -eu
cd /home/manuel/code/others/sculpt-lab
kernel=${KERNEL:-sel4}
exec qemu-system-x86_64 \
    -machine q35,accel=kvm -cpu host -smp 2 -m 6144 \
    -vga none -device VGA,xres=1024,yres=768 \
    -drive "file=sculpt-falkon-$kernel.img,format=raw,snapshot=on" \
    -nic user,model=e1000 -serial stdio "$@"

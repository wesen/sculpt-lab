#!/bin/bash
# Start a disposable persistent qcow2 file or cold boot the previous one.
# First argument = independent disk name; second argument = boot-specific log.
set -euo pipefail
ticket=$(cd "$(dirname "$0")/.." && pwd)
area=$PWD/build/js-services
image=$area/x86_64/var/run/sculpt_image.img
base=$area/$1.img
disk=$area/$1.qcow2
name=svc-$2
[[ $1 =~ ^[a-zA-Z0-9_-]+$ && $2 =~ ^[a-zA-Z0-9_-]+$ ]]
if [[ ! -f $disk ]]; then
    test ! -e "$base"
    cp --sparse=always "$image" "$base"
    qemu-img create -f qcow2 -F raw -b "$base" "$disk"
fi
sha256sum "$base"
cd "$area"
tmux -L sculpt-lab new-session -d -s "$name" \
    "set -o pipefail; qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 1 -m 2048 \
    -vga none -device VGA,xres=1024,yres=768 -drive file='$disk',format=qcow2 \
    -nic user,model=e1000 -display none -serial stdio \
    -monitor unix:$name.sock,server=on,wait=off 2>&1 | tee '$ticket/sources/$name.log'"
echo "Monitor socket at $area/$name.sock"

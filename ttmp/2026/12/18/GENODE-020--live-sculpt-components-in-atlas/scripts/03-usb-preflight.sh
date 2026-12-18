#!/bin/bash
# Non-destructive preflight. No host disk, USB passthrough or persistent firmware writes.
set -euo pipefail
out=$(dirname "$(realpath "$0")")/../sources/local
tag=${1:?new guest name}
test ! -e "../$tag.sock"
test ! -e "$out/$tag.serial"
image=${3:-../atlas-hw.img}
firmware=()
if [[ ${2:-uefi} == uefi ]]; then
  cp /usr/share/OVMF/OVMF_VARS_4M.fd "$out/$tag.vars"
  firmware=(-drive if=pflash,unit=0,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd
            -drive "if=pflash,unit=1,format=raw,file=$out/$tag.vars")
fi
exec flock /tmp/genode15-qemu.lock qemu-system-x86_64 \
  -machine q35,accel=kvm,memory-backend=ram -cpu host -smp 2 -m 8192 \
  -object memory-backend-memfd,id=ram,size=8192M \
  "${firmware[@]}" \
  -device qemu-xhci,id=xhci -drive "file=$image,if=none,format=raw,snapshot=on,id=stick" \
  -device usb-storage,drive=stick,bus=xhci.0,removable=on,bootindex=1 \
  -vga none -device VGA,xres=1920,yres=1080 -nic user,model=e1000 \
  -serial stdio -display none -monitor "unix:../$tag.sock,server=on,wait=off" >"$out/$tag.serial" 2>&1

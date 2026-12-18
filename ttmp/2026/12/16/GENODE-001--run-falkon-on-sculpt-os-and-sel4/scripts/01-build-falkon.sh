#!/bin/bash
set -eu
cd /home/manuel/code/others/sculpt-lab/genode-26.10
root=$(pwd)
export PATH="$root/build/venv/bin:$root/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
prefix="$root/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
kernel=${1:-sel4}
if [ "$kernel" = sel4 ]; then
    ./tool/depot/create -j4 genodelabs/bin/x86_64/base-sel4-x86 CROSS_DEV_PREFIX="$prefix"
fi
dir=build/x86_64
if [ "$kernel" = hw ]; then dir=build/hw; fi
RUN_OPT="--image-disk_size 1024" make -C "$dir" run/sculpt_image KERNEL="$kernel" BOARD=pc SCULPT=falkon DEPOT=tar LOG=core CROSS_DEV_PREFIX="$prefix"
cp "$dir"/var/run/sculpt_image.img "../sculpt-falkon-$kernel.img"
sgdisk --change-name='3:GENODE*' "../sculpt-falkon-$kernel.img"

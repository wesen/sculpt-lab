#!/bin/bash
# Run inside the prepared Genode 26.10 checkout. Use the native fixture's
# source-built archives and bootloader, plus private compiler and run outputs.
set -euo pipefail
export PATH="$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
area=$PWD/build/js-services
depot=$area/depot
dir=$area/x86_64
mkdir -p "$depot/genodelabs" "$dir/etc"
for type in api bin pkg raw src; do
    if [[ ! -e $depot/genodelabs/$type ]]; then
        ln -s "$PWD/depot/genodelabs/$type" "$depot/genodelabs/"
    fi
done
if [[ ! -e $depot/cproc ]]; then ln -s "$PWD/depot/cproc" "$depot/"; fi
if [[ ! -e $dir/Makefile ]]; then cp -P build/x86_64/Makefile "$dir/"; fi
sed 's/-j4/-j2/g' build/x86_64/etc/build.conf >"$dir/etc/build.conf"
cp build/x86_64/etc/specs.conf "$dir/etc/"
./repos/gems/experiments/js_services/build "$depot"
boot=$PWD/build/boot/disk
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--depot-dir $depot --image-disk_size 1024 --image-grub2-dir $boot --image-bender $boot/boot/bender" \
    make -C "$dir" run/sculpt_image KERNEL=sel4 BOARD=pc SCULPT=services \
         DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
image=$dir/var/run/sculpt_image.img
sgdisk --change-name='3:GENODE*' "$image"
sgdisk -v "$image"
sha256sum "$image" "$depot/lab/bin/x86_64/js_service/local/js_service"

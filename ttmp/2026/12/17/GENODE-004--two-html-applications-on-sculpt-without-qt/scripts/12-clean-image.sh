#!/bin/bash
# From the Genode checkout after 07-clean-build.sh and the standard native disks.
# The run tool gets an alternate depot. Neither original disk nor native ELF is replaced.
set -euo pipefail
lab=$PWD/build/native-clean/depot/lab
area=$PWD/build/native-clean-guest
depot=$area/depot
image=$PWD/build/source-native-sel4.img
app=bin/x86_64/native_html/local/native_html
test -s "$lab/$app"
test ! -e "$image"
mkdir "$area"
mkdir -p "$depot/genodelabs" "$area/tool" "$area/build"
ln -s "$lab" "$depot/lab"
ln -s "$PWD/depot/cproc" "$depot/cproc"
for type in api bin pkg raw src; do
    ln -s "$PWD/depot/genodelabs/$type" "$depot/genodelabs/$type"
done
# Keep the checker's paths relative to this depot and the original boot binaries.
cp tool/check-sculpt-image "$area/tool/"
ln -s "$PWD/build/boot" "$area/build/boot"
boot=$PWD/build/boot/disk
cross=$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
RUN_OPT="--depot-dir $depot --image-disk_size 1024 --image-grub2-dir $boot --image-bender $boot/boot/bender" \
    make -C build/x86_64 run/sculpt_image KERNEL=sel4 BOARD=pc \
        SCULPT=native DEPOT=tar LOG=core CROSS_DEV_PREFIX="$cross"
cp build/x86_64/var/run/sculpt_image.img "$image"
sgdisk --change-name='3:GENODE*' "$image"
sgdisk -v "$image"
"$area/tool/check-sculpt-image" "$image" native
sha256sum "$image"
sha256sum "$lab/$app"

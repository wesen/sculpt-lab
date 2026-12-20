#!/bin/bash
# Only the saved fixture images. Use a fresh mktemp -d directory on the second host.
set -euo pipefail
dir=${1:?private directory on uu}
[[ $dir =~ ^/tmp/sculpt59\.[[:alnum:]]+$ ]]
cd "$(dirname "$0")"/../sources/local
sha256sum fine59.img slab59.img > boot-images.sha256
tar -Scf - fine59.img slab59.img boot-images.sha256 | zstd -T2 -2 -c |
    ssh -o BatchMode=yes uu "cd $dir && zstd -dc | tar -xf - && sha256sum -c boot-images.sha256"

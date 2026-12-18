#!/bin/bash
set -eu
image=../sculpt-21-10.img
if [[ ! -e $image ]]; then
    curl -fLsS https://genode.org/files/sculpt/sculpt-21-10.img -o "$image"
fi
echo "a6c1cf9b438f084fa9fe6b8dabc256e5f62c51eecdcfecb47fd262427a4d1444  $image" | sha256sum --check

#!/bin/bash
# Run after stage.sh from the Genode source root with no other Ninja process.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
(cd build/blink/out && python3 "$here/graph.py")
export PATH=$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/home/manuel/.local/share/pnpm:/home/manuel/.local/bin:/home/manuel/.nvm/versions/node/v24.18.0/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin
cd build/blink/out
nice -n 10 ninja -f uu.ninja -j5 third_party/blink/genode:document icudtl.dat gen/third_party/blink/public/resources/blink_resources.pak gen/third_party/blink/public/strings/blink_strings_en-US.pak
nice -n 10 ninja -f uu.ninja -j5 genode_browser:browser headless_lib_strings.pak headless_lib_data.pak

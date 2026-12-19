#!/bin/bash
# Build a diagnostic boot module and pack the already staged Fleet deployment.
# Run from a prepared Genode checkout with no other pack in progress.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here/../..")
out=$(realpath "$here/../sources/local")
g=$(realpath "$day"/GENODE-014--*)
orig=$(realpath "$day"/GENODE-015--*/scripts/04-rom)
b="$out/rom"
name=${1:-trace}
[[ $name =~ ^[a-zA-Z0-9_-]+$ && ! -e "$out/$name.img" ]]
export PATH="$PWD/build/venv/bin:$PWD/build/utils/usr/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin"
if [[ ! -f "$b/Makefile" ]];then ./tool/create_builddir x86_64 BUILD_DIR="$b";fi
server=src/server/cached_fs_rom
mkdir -p "$b/probe/$server"
cp repos/os/$server/{target.mk,session_requests.h} "$b/probe/$server/"
cc="$b/probe/$server/main.cc"
python3 -B "$orig/instrument.py" "$cc" normal
python3 -B - "$cc" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
src=p.read_text()
# Allocation and RPC dispatch are serialized by the server entrypoint.
for key,after in [
  ("int _ref_count = 0;", """
    inline static unsigned next_object = 0;
    unsigned const object = ++next_object;"""),
  ("Dataspace_capability ds = _ram_ds.cap();", """
        log("ROMUSE object=", object, " bytes=", file_size, " refs=", _ref_count, " path=", path);"""),
]:
    assert src.count(key)==1
    src=src.replace(key,key+after)
p.write_text(src)
PY
sed -e "s|$g/sources/local/build/probe|$b/probe|" -e 's|repos/base-sel4|repos/base-hw|g; s|KERNEL := sel4|KERNEL := hw|' "$g/sources/local/build/etc/build.conf" >"$b/etc/build.conf"
make -C "$b" -j2 server/cached_fs_rom KERNEL=hw BOARD=pc 'CC_OLEVEL=-O2 -g0' CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
grep -aq 'ROMUSE object=' "$b/bin/cached_fs_rom"
sha256sum "$b/bin/cached_fs_rom"
# Extend only this invocation of the existing packaging script.
pack=$(realpath "$day"/GENODE-019--*/scripts/05-pack.sh)
sed "1cset probe_root {$b}" "$orig/probe.inc" > "$out/rom.inc"
sed -e "s|^here=.*|here=$(dirname "$pack")|" \
    -e "/^if .*profile == atlas/a printf 'source {$out/rom.inc}\\\\n' >> \"\$stage/hw.inc\"" "$pack" > "$out/pack.sh"
bash "$out/pack.sh" fleet fleet17
cp --sparse=always "$day"/GENODE-030--*/sources/local/pack/fleet17.img "$out/$name.img"
sha256sum "$out/$name.img"

#!/bin/bash
# Hook only the private base-hw final link, using existing server and image scripts.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
day=$(realpath "$here/../../../18")
out=$(realpath "$here/../sources/local")
pack=$(realpath "$day"/GENODE-019--*/scripts/05-pack.sh)
rom=$(realpath "$day"/GENODE-017--*/sources/local)
test -f "$rom/rom/bin/cached_fs_rom"
test -f "$out/core/bin/core-hw-pc.a"
test ! -f "$out/grants.img"
cat >"$out/core.inc" <<EOF
source {$rom/rom.inc}
set private_core {$out/core/bin/core-hw-pc.a}
EOF
cat >>"$out/core.inc" <<'EOF'
proc stage_private_core {cmd op} {
    global private_core
    if {[lindex $cmd 3] ne "[run_dir]/genode/core.elf"} {return}
    set archive [lindex $cmd 1]
    if {$archive ne "[run_dir]/genode/core-hw-pc.a"} {error "expected core-hw-pc.a"}
    copy_file $private_core $archive
    puts "Grant probe [exec sha256sum $archive]"
}
trace add execution build_core enter stage_private_core
EOF
sed -e "1s|.*|#!/bin/bash|" -e "s|^here=.*|here=$(dirname "$pack")|" \
    -e "/^if .*profile == atlas/a printf 'source {$out/core.inc}\\\\n' >> \"\$stage/hw.inc\"" "$pack" > "$out/pack.sh"
bash "$out/pack.sh" fleet grants53
mv "$day"/GENODE-030--*/sources/local/pack/grants53.img "$out/grants.img"

#!/bin/bash
# Build a separate instrumented base-hw core. No changes to the production tree.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
b=$(realpath "$here/../sources/local")/core
old=$(realpath "$here"/../../../17/GENODE-006--*/scripts/10-ram-dataspaces)
mkdir -p "$b/etc" "$b/trace-base"
cp build/hw/etc/specs.conf "$b/etc/"
if ! test -e "$b/Makefile"; then ln -s "$PWD/tool/builddir/build.mk" "$b/Makefile"; fi
cat > "$b/etc/build.conf" <<EOF
GENODE_DIR := $PWD
BASE_DIR := $b/trace-base
CONTRIB_DIR := $PWD/contrib
BOARD := pc
KERNEL := hw
CROSS_DEV_PREFIX := $PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-
REPOSITORIES := $PWD/repos/base-hw $b/trace-base $PWD/repos/os
CC_OLEVEL := -O2 -g0
EOF
(cd repos/base && sha256sum -c "$old/base.sha256")
cp -a repos/base/. "$b/trace-base/"
patch --batch --fuzz=0 -d "$b/trace-base" -p1 < "$old/trace.patch"
python3 - "$b/trace-base/src/core" <<'PY'
from pathlib import Path
import sys
base=Path(sys.argv[1])
def replace(file,*pairs):
    p=base/file
    text=p.read_text()
    for old,new in pairs:
        assert text.count(old)==1,old
        text=text.replace(old,new)
    p.write_text(text)
replace("include/dataspace_component.h",("struct Attr { addr_t base;", "unsigned trace_id = 0;\n\t\tstruct Attr { addr_t base;"))
replace("include/ram_dataspace_factory.h",
 ('"browser", "panel",','"vault", "relay", "relay_ui", "monitor", "monitor_ui", "files", "files_ui", "desktop_notes", "desktop_notes_ui", "tasks", "tasks_ui", "indexer", "notebook", "notebook_ui",'),
 ('sizeof("content_renderer")','sizeof("desktop_notes_ui")'),
 ('char const *event, size_t bytes','char const *event, size_t bytes, unsigned object = 0'),
 ('"RDS ", _trace_pd','"GRANT ", _trace_pd'),
 ('event, " ", bytes);','event, " ", bytes, " ", object);'))
replace("ram_dataspace_factory.cc",
 ('_trace("alloc", ds.size());','ds.trace_id = unsigned(_trace_seq+1);\n\t_trace("alloc", ds.size(), ds.trace_id);'),
 ('_trace("free", ds_size);','_trace("free", ds_size, ds->trace_id);'))
PY
make -j4 -C "$b" core/hw KERNEL=hw BOARD=pc CROSS_DEV_PREFIX="$PWD/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-" 'CC_OLEVEL=-O2 -g0'
grep -aq 'GRANT ' "$b/bin/core-hw-pc.a"

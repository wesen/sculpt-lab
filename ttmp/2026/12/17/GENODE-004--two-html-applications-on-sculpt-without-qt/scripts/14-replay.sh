#!/bin/bash
# Replay the checked-in observations. No QEMU, Genode build or private SDK needed.
set -euo pipefail
cd "$(dirname "$0")/.."
for root in sources/reused-v8 sources; do
    for kernel in sel4 hw; do
        python3 scripts/04-check-native.py "$kernel" "$root/$kernel-events.txt" \
            --frames "$root/screenshots" | cmp - "$root/$kernel-replay.txt"
        echo "$root $kernel events, exits, sampled resources and eight frames passed"
    done
    python3 scripts/11-check-edits.py "$root/edited-events.txt" | cmp - "$root/edited-replay.txt"
    python3 scripts/08-check-series.py "$root/series-events.txt" | cmp - "$root/series-summary.txt"
    echo "$root edited form, mouse and 90 submissions passed"
done
python3 scripts/04-check-native.py sel4 sources/clean/sel4-events.txt \
    --frames sources/clean/screenshots | cmp - sources/clean/sel4-replay.txt
cd sources
sha256sum --quiet -c frame-pairs.sha256
(cd reused-v8 && sha256sum --quiet -c ../frame-pairs.sha256)
(cd clean && grep ' screenshots/sel4' ../frame-pairs.sha256 | sha256sum --quiet -c -)
for frame in 89-ret 90-ret 92-ret; do
    cmp "screenshots/native-series-$frame.png" "reused-v8/screenshots/reuse-series-$frame.png"
done
echo "Clean seL4 trace, all paired frame digests and three long-run frames passed"
python3 - <<'PY'
from pathlib import Path
def entries(file):
    return dict((path, digest) for digest, path in
                (line.split() for line in Path(file).read_text().splitlines()))
app = "depot/lab/bin/x86_64/native_html/local/native_html"
first = entries("native-binaries.sha256")
second = entries("clean-binaries.sha256")
assert set(first) == set(second) and len(first) == 32
assert [item for item in first if first[item] != second[item]] == [app]
for files, audit, disk in ((first, "standalone-audit.txt", "disks.txt"),
                           (second, "clean-audit.txt", "clean-disk.txt")):
    record, = [s for s in Path(audit).read_text().splitlines() if s.endswith(" " + app)]
    assert record.split()[0] == files[app]
    lines = [s for s in Path(disk).read_text().splitlines() if s.endswith(" " + app)]
    assert len(lines) == (2 if files is first else 1)
    assert all(line.split()[0] == files[app] for line in lines)
print("The two ordinary disk records and clean disk record match their build digests")
print("Only native_html differs among the 32 binary entries")
PY

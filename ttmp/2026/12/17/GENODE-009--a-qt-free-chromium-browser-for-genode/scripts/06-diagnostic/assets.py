"""Repack the exact resource list of the recorded Headless GN target."""
from compile import early, legacy, src
from pathlib import Path
import hashlib
import subprocess
import sys

outputs = set()
for line in (legacy / "toolchain.ninja").read_text().splitlines():
    if not line.startswith("build headless_lib_"):
        continue
    name = line.split()[1]
    assert name in {"headless_lib_data.pak", "headless_lib_strings.pak"}
    outputs.add(name)
    inputs = [legacy / item for item in line.split() if item.startswith("gen/") and item.endswith(".pak")]
    assert inputs and all(path.is_file() for path in inputs)
    assert all("qtwebengine" not in path.name.lower() for path in inputs)
    print("Repacking", name, len(inputs), "resource files", flush=True)
    subprocess.run([sys.executable, "-B", src / "tools/grit/pak_util.py", "repack", early / name, *inputs],
                   cwd=early, check=True)
assert outputs == {"headless_lib_data.pak", "headless_lib_strings.pak"}
icu = early / "icudtl.dat"
if not icu.exists():
    icu.symlink_to(legacy / icu.name)
assert icu.samefile(legacy / icu.name)
for name in [icu.name, *sorted(outputs)]:
    path = early / name
    print(path.name, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())

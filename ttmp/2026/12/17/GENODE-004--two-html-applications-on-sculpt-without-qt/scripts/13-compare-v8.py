"""Locate the differences between the ordinary and clean builds. Run from Genode."""
from pathlib import Path
import binascii
import filecmp
import re
import shlex
import subprocess
import tempfile

regular, clean = Path("."), Path("build/native-clean")
out = Path("build/native-v8/out")
app = Path("depot/lab/bin/x86_64/native_html/local/native_html")


def read_snapshot(path):
    array = path.read_text().split("blob_data[] = {", 1)[1].split("}", 1)[0]
    return bytes(int(s) for s in array.split(",") if s.strip())


def compare(a, b):
    return filecmp.cmp(a, b, shallow=False)


def snapshot_action(directory):
    rules = subprocess.check_output(["ninja", "-C", directory, "-t", "commands",
                                     "v8_monolith"], text=True)
    rule, = [s for s in rules.splitlines() if " ./host/mksnapshot " in s]
    return shlex.split(rule)


for area in ("obj", "host/obj"):
    trees = [set(f.relative_to(root) for f in (root / out / area).rglob("*.o"))
             for root in (regular, clean)]
    assert trees[0] == trees[1]
    different = [f for f in sorted(trees[0]) if not compare(f, clean / f)]
    print(area, len(trees[0]), "objects,", len(different), "differ", *different)

for f in (out.parent / "gn/gn", out / "host/mksnapshot",
          out / "gen/v8/embedded.S", out / "icudtl.dat"):
    print(f, "identical", compare(f, clean / f))

def client(root):
    exe = root / app
    elf = bytearray(exe.read_bytes())
    headers = subprocess.check_output(["readelf", "-SW", exe], text=True)
    parts = re.findall(r"\[\s*\d+\]\s+(\S+)\s+PROGBITS\s+\S+\s+([0-9a-f]+)\s+([0-9a-f]+)", headers)
    (offset, size), = [(int(pos, 16), int(n, 16)) for k, pos, n in parts if "blob_data" in k]
    snapshot = read_snapshot(root / out / "gen/v8/snapshot.cc")
    assert len(snapshot) == size and elf[offset:offset+size] == snapshot
    print(exe, "startup data at", offset, "length", size)
    end, = [int(pos, 16) + int(n, 16) for k, pos, n in parts if k == ".gnu_debuglink"]
    # GNU debuglink ends with the 32-bit CRC of the separate debug file.
    debug = exe.parents[1] / "local.build/debug/native_html.debug"
    assert int.from_bytes(elf[end-4:end], "little") == binascii.crc32(debug.read_bytes())
    print("Verified debug CRC at", end-4)
    elf[offset:offset+size] = bytes(size)
    elf[end-4:end] = bytes(4)
    return snapshot, elf

first, a = client(regular)
second, b = client(clean)
assert len(first) == len(second)
print("Different snapshot bytes", sum(x != y for x, y in zip(first, second)))
print("Identical outside the snapshot and debuglink checksum", a == b)
assert a == b

action = snapshot_action(out)
assert action == snapshot_action(clean / out)
print("Identical mksnapshot commands. Seed", action[action.index("--random-seed") + 1])
# Repeat the observed action with distinct output paths to preserve both builds.
with tempfile.TemporaryDirectory(dir=Path("build").resolve()) as scratch:
    for flag, name in (("--embedded_src", "embedded.S"), ("--startup_src", "snapshot.cc")):
        action[action.index(flag) + 1] = str(Path(scratch) / name)
    subprocess.run(action, cwd=out, check=True)
    third = read_snapshot(Path(scratch) / "snapshot.cc")
    print("Repeat snapshot length", len(third), "same as ordinary", first == third,
          "same as clean", second == third)
    print("Repeat embedded assembly identical", compare(Path(scratch) / "embedded.S", out / "gen/v8/embedded.S"))

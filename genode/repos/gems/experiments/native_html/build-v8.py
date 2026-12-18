"""Build a standalone V8 from the Genode Chromium source archive."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
root = Path.cwd()
chromium = root / "depot/cproc/src/qt6_webengine/2026-10-27-a/src/lib/qt6_webengine/src/3rdparty/chromium"
build = root / "build/native-v8"
tree = build / "chromium"
out = build / "out"
gn = build / "gn/gn"

# This GN distribution requires a version string for its --version output.
# Its bootstrap uses the host compiler and Ninja, without configuring Qt.
subprocess.run([sys.executable, chromium.parent / "gn/build/gen.py",
                "--out-path", gn.parent, "--no-last-commit-position", "--allow-warnings",
                "--cc", "/usr/bin/cc", "--cxx", "/usr/bin/c++", "--ld", "/usr/bin/c++",
                "--ar", "/usr/bin/ar", "--qt-version", "6.8.3.qtwebengine.qt.io"], check=True)
subprocess.run(["ninja", "-C", gn.parent, "-j4", "gn"], check=True)

# Keep the depot immutable. Only copy the path to the patched platform
# source, linking all its siblings to the original archive.
original = chromium
private = tree
for part in Path("v8/src/base/platform/platform-posix.cc").parts:
    private.mkdir(parents=True, exist_ok=True)
    for source in original.iterdir():
        link = private / source.name
        if source.name != part and not link.is_symlink():
            link.symlink_to(source)
    original = original / part
    private = private / part
patch = here / "v8-genode.patch"
if not private.exists() or private.stat().st_mtime < max(
        patch.stat().st_mtime, original.stat().st_mtime):
    temporary = private.with_suffix(".new")
    subprocess.run(["patch", "--batch", "-o", temporary, original, patch], check=True)
    temporary.replace(private)
if not (tree / "genode").is_symlink():
    (tree / "genode").symlink_to(here / "gn")

if sys.argv[1:] == ["--prepare-only"]:
    sys.exit(0)

args = (here / "gn/args.gn").read_text() + f'genode_root = "{root}"\n'
subprocess.run([gn, "gen", out, f"--root={tree}", f"--dotfile={here}/gn/v8.gn",
                f"--script-executable={sys.executable}", f"--args={args}"],
               check=True)
subprocess.run(["ninja", "-C", out, "-j4", "v8_monolith", "icudtl.dat"], check=True)

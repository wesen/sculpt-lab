"""Generate a separate Blink core graph and inventory its inputs. Never part of the client build."""
from pathlib import Path
import shlex
import subprocess
import sys

root = Path.cwd()
base = root / "build/native-v8"
probe = root / "build/blink-core-audit"
tree = probe / "tree"
out = probe / "out"
target = "third_party/blink/renderer/core:core"
node = Path(sys.argv[1]).resolve(strict=True)
assert (base / "gn/gn").is_file()

# Change exactly two GN files and supply one missing host executable inside
# a private source tree. All siblings point at the preceding V8 source tree.
screen = "third_party/screen-ai/BUILD.gn"
qr = "components/qr_code_generator/BUILD.gn"
binary = "third_party/node/linux/node-linux-x64/bin/node"
edits = [Path(p) for p in (screen, qr, binary)]
directories = {p for file in edits for p in file.parents}
for parent in sorted(directories):
    source, dest = base / "chromium" / parent, tree / parent
    dest.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        for path in source.iterdir():
            child = parent / path.name
            if child not in directories and child not in edits and not (tree / child).is_symlink():
                (tree / child).symlink_to(path)
if not (tree / binary).is_symlink():
    (tree / binary).symlink_to(node)
assert (tree / binary).resolve() == node

s = (base / "chromium" / screen).read_text()
line = 'data_deps = [ "//third_party/screen-ai/linux:screen_ai_resources" ]'
assert "testonly = true" in s and s.count(line) == 1
(tree / screen).write_text(s.replace(line, "data_deps = []"))
s = (base / "chromium" / qr).read_text()
s = s.replace("if (!is_qtwebengine)", "if (enable_rust)")
(tree / qr).write_text(s.replace("if (is_qtwebengine)", "if (!enable_rust)"))

dotfile = probe / "renderer.gn"
dotfile.write_text('import("//.gn")\nroot = "//' + target + '"\n')
preset = root / "repos/gems/experiments/native_html/gn/args.gn"
args = "\n".join(line for line in preset.read_text().splitlines()
                 if not line.startswith(("v8_enable_lite_mode =", "v8_monolithic =")))
args += f'\ngenode_root = "{root}"\n'
args += """use_qt = false
use_gtk = false
use_gio = false
use_ozone = true
ozone_auto_platforms = false
ozone_platform_headless = true
ozone_platform_x11 = false
ozone_platform = "headless"
use_xkbcommon = false
enable_screen_ai_service = false
enable_nacl = false
enable_reporting = false
enable_supervised_users = false
use_dawn = false
skia_use_dawn = false
angle_enable_swiftshader = false
dawn_use_swiftshader = false
enable_vulkan = false
build_with_tflite_lib = false
use_cups = false
use_alsa = false
use_pulseaudio = false
use_kerberos = false
use_bundled_fontconfig = true
use_system_freetype = false
use_system_libjpeg = false
use_system_libpng = false
use_system_harfbuzz = false
use_vaapi = false
is_cfi = false
chrome_pgo_phase = 0
dawn_enable_vulkan = false
enable_chromium_prelude = false
use_viz_debugger = false
enable_swiftshader = false
enable_swiftshader_vulkan = false
devtools_fast_bundle = false
devtools_skip_typecheck = false
"""
subprocess.run([base / "gn/gn", "gen", out, f"--root={tree}", f"--dotfile={dotfile}",
                f"--script-executable={sys.executable}", f"--args={args}"], check=True)

def ninja(*args):
    return subprocess.check_output(["ninja", "-C", out, *args], text=True).splitlines()

trial = ninja("-n", target)
print("Ninja dry run only", *trial[-4:], sep="\n")
paths = {shlex.split(line)[0] for line in ninja("-t", "inputs", target)}
sources = [p for p in paths if p.startswith("../tree/")]
missing = sorted(p for p in sources if not (out / p).is_file())
print("All named inputs", len(paths), "source paths", len(sources), "missing", len(missing))
if missing:
    raise ValueError(missing)
rules = (out / "obj/third_party/blink/renderer/core/core.ninja").read_text()
assert "-DTOOLKIT_QT" not in rules and "QtWebEngineCore" not in rules
print("No Qt toolkit define in core.ninja. No Blink object, library or guest was built by this probe.")

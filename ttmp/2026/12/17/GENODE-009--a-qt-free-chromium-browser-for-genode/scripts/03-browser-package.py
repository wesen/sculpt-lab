"""Check the browser's runtime sources and, when present, the final binary."""
from pathlib import Path
import argparse
import re
import subprocess


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def needed(path):
    return set(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', run("readelf", "-d", path)))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--depot", type=Path, help="also verify the staged local publisher")
parser.add_argument("--app", type=Path, default=Path("repos/gems/experiments/web_browser"),
                    help="browser source directory corresponding to the checked package")
opts = parser.parse_args()
app = opts.app
runtime = app / "pkg/runtime"
config = app / "raw/web_browser.config"
for script in ("build", "stage", "publisher"):
    run("bash", "-n", app / script)
run("tool/hid", "check", runtime)
run("tool/hid", "check", config)
print(run("tool/hid", "subnodes", "runtime | + requires", runtime))
roms = set(run("tool/hid", "get", "runtime | + content | + rom | : name", runtime).splitlines())
assets = set(run("tool/hid", "get", "config | + vfs | + dir assets | + rom | : name", config).splitlines())
assert assets == {"headless_lib_strings.pak", "headless_lib_data.pak", "icudtl.dat", "start.html", "start.js"}
print("HID accepted", len(roms), "ROM entries and", len(assets), "browser assets")
files = {}
for archive in (app / "pkg/archives").read_text().splitlines():
    publisher, group, name, version = archive.split("/")
    if publisher == "lab":
        continue
    directory = Path("depot") / publisher / ("bin/x86_64" if group == "src" else group) / name / version
    for path in directory.iterdir():
        if path.name in roms:
            files[path.name] = path
modules = sorted(name for name in roms if name.endswith(".lib.so"))
for module in modules:
    path = files[module]
    links = needed(path)
    assert links <= set(modules) | {"ld.lib.so"}, (path, links)
    print(module, "needs", *sorted(links) or ["no dynamic libraries"])
assert not any(name.startswith(("libQt", "qt6_", "libqgenode")) for name in roms)
assert set(files) == set(modules) | {"Vera.ttf", "VeraMono.ttf"}
raw = roms - set(files) - {"web_browser"}
assert raw == assets | {"web_browser.config", "fonts.conf"}
for path in [config, app / "raw/start.html", app / "raw/start.js", app.parent / "blink/raw/fonts.conf"]:
    assert path.stat().st_size
if opts.depot:
    for name in raw:
        assert (opts.depot / "lab/raw/web_browser/local" / name).stat().st_size
    for name in ("archives", "runtime"):
        assert (opts.depot / "lab/pkg/web_browser/local" / name).read_bytes() == (app / "pkg" / name).read_bytes()
    binary = opts.depot / "lab/bin/x86_64/web_browser/local/web_browser"
    links = needed(binary)
    print(binary, "needs", *sorted(links))
    assert links <= set(modules) | {"ld.lib.so"}
else:
    print("Pre-link checks only. Repeat with --depot after packaging.")

"""Audit the standalone build in a prepared Genode checkout after a native image build."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

build = Path("build/native-v8")
out = build / "out"
archive = out / "obj/v8/libv8_monolith.a"
native = Path("depot/lab/bin/x86_64/native_html/local/native_html")
# Match build products, switches and toolkit directories. The Chromium *sources*
# legitimately come from depot/cproc/src/qt6_webengine, through a private tree.
qt = re.compile(
    r"TOOLKIT_QT|QtWebEngineCore|libQt[56]|/qt6_(?:base|component)/|"
    r"/(?:build/tool/qt6|depot/cproc/bin/x86_64/qt6_)|/(?:QtCore|QtGui|QtWidgets)/|"
    r"\bQApplication\b|\bQWebEngine\w+|\bfalkon\b", re.I)


def lines(*command):
    return subprocess.check_output(command, text=True).splitlines()


def inspect(name, entries):
    for line in entries:
        if qt.search(line):
            raise ValueError(f"{name} includes a Qt input: {line}")
    print(name, len(entries), "lines checked")


for path in [build / "gn/gn", native]:
    dynamic = lines("readelf", "-d", path)
    inspect(str(path), dynamic)
    print("  NEEDED", *re.findall(r"\(NEEDED\).*?\[(.*?)\]", "\n".join(dynamic)))

inputs = lines("ninja", "-C", out, "-t", "inputs", "v8_monolith")
inspect("Ninja inputs", inputs)
if "../chromium/v8/src/base/platform/platform-posix.cc" not in inputs:
    raise ValueError("The GN graph is missing the private platform source")
commands = lines("ninja", "-C", out, "-t", "commands", "v8_monolith")
inspect("Ninja commands", commands)
platform = "obj/v8/v8_libbase/platform-posix.o"
if not any(line.endswith(" -o " + platform) and all(token in line for token in
               ("genode-x86-g++", "-DV8_JITLESS", "-DV8_LITE_MODE", "-D__GENODE__"))
           for line in commands):
    raise ValueError("No cross-compile command with the V8 interpreter flags")
headers = lines("ninja", "-C", out, "-t", "deps")
inspect("Ninja compiler dependencies", headers)
if not any(line.startswith(platform + ": #deps") and line.endswith("(VALID)") for line in headers):
    raise ValueError("Missing compiler dependencies for platform-posix.o")

members = lines("ar", "t", archive)
inspect("Monolithic archive", members)
if sum(Path(entry).name == "platform-posix.o" for entry in members) != 1:
    raise ValueError("Expected one platform-posix.o in the monolith")
member = subprocess.check_output(["ar", "p", archive, "platform-posix.o"])
if member != (out / platform).read_bytes():
    raise ValueError("Platform member differs from the Genode compiler output")
print("Target platform member matches", hashlib.sha256(member).hexdigest())
features = json.loads((out / "v8_features.json").read_text())
for key, value in {"lite_mode": True, "webassembly": False, "i18n_support": True,
                   "pointer_compression": False, "sandbox": False}.items():
    if features["v8_enable_" + key] != value:
        raise ValueError("Unexpected V8 configuration for " + key)
    print("  v8_enable_" + key, value)
link_map = Path("build/native-objects/native.map").read_text().splitlines()
inspect("Genode linker map", link_map)
if not any("libv8_monolith.a(platform-posix.o)" in line for line in link_map):
    raise ValueError("The guest link did not select the private V8 platform object")

for path in [build / "gn/gn", archive, out / "icudtl.dat", native]:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print(digest, path.stat().st_size, path)

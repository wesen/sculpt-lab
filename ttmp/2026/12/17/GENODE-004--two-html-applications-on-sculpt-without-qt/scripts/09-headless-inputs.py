"""Measure the old optional Chromium Headless graph, independent of the V8 build."""
from collections import Counter
from pathlib import Path
import shlex
import subprocess

out = Path("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/"
           "qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
marker = "/src/3rdparty/chromium/"
graph = subprocess.check_output(
    ["ninja", "-C", out, "-t", "inputs", "headless_shell"], text=True)
paths = {}
quoted = 0
for line in graph.splitlines():
    if marker not in line:
        continue
    # Ninja renders shell-escaped names. In particular the node_modules/@...
    # records include quotes around the entire relative path.
    path, = shlex.split(line)
    quoted += int(path != line)
    name = path.split(marker, 1)[1]
    paths[name] = (out / path).is_file()

missing = sorted(name for name, present in paths.items() if not present)
print("Chromium source inputs", len(paths))
print("Shell-quoted records", quoted)
print("Existing regular files", sum(paths.values()))
print("Missing files", len(missing))
for group, count in Counter("/".join(p.split("/")[:2]) for p in missing).most_common():
    print(group, count)
print()
print(*missing, sep="\n")

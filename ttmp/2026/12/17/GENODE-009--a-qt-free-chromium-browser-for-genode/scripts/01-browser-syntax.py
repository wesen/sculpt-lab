#!/usr/bin/env python3
"""Probe one translation unit with the resolved Chromium GN compiler command."""
import argparse
from pathlib import Path
import shlex
import subprocess

args = argparse.ArgumentParser(description=__doc__)
args.add_argument("--generated", type=Path, help="Optional fallback for missing generated interfaces, syntax checking only")
args.add_argument("sources", type=Path, nargs="*", default=[Path("../tree/genode_browser/browser.cc")])
opts = args.parse_args()
lab = Path.cwd() / "build/headless-lab"
out = lab / "out"
cmd = shlex.split((lab / "browser.commands").read_text().splitlines()[-1])
assert cmd[1:3] == ["-MMD","-MF"] and cmd[-4:-2] == ["-c", "../tree/genode_browser/browser.cc"]
cmd = cmd[:1]+cmd[4:-4]
assert "-DTOOLKIT_QT" not in cmd and "-D__GENODE__" in cmd
if opts.generated:
    print("Using additional generated headers for syntax only", opts.generated, flush=True)
    for flag in cmd.copy():
        if flag.startswith("-Igen"):
            cmd.append("-I"+str(opts.generated.resolve())+flag[len("-Igen"):])
for source in opts.sources:
    print("Syntax probe", source, flush=True)
    if subprocess.run(cmd + ["-fsyntax-only", source],cwd=out).returncode:
        raise SystemExit(1)
    print("Syntax OK", source,flush=True)

"""Check one complete duo boot log, from first load to both parent exits.

This checks serial evidence only. Check focus and the visible counter values
against the screenshots separately. Run with python3 and one log path.
"""
import re
import sys
from pathlib import Path


def check(lines):
    loaded, returned, exited = set(), set(), set()
    roles = {"alpha", "beta"}
    latest = {}
    for lineno, line in enumerate(lines, 1):
        if "illegal READ" in line or "illegal WRITE" in line:
            raise ValueError(f"fault on line {lineno}: {line}")
        if match := re.search(r'\[init -> runtime -> html_(alpha|beta)\] duo loaded "(\w+)" (\w+)', line):
            child, role, ok = match.groups()
            if child != role or ok != "true":
                raise ValueError(f"unexpected document load on line {lineno}")
            loaded.add(role)
        if match := re.search(r'manager\] duo (html_alpha|html_beta|depot_rom) bytes=(\d+) caps=(\d+)', line):
            child, ram, caps = match.groups()
            latest[child] = (int(ram), int(caps), lineno)
        if match := re.search(r'\[init -> runtime -> html_(alpha|beta)\] duo event loop returned "(\w+)" (-?\d+)', line):
            child, role, code = match.groups()
            if loaded != roles or child != role or code != "0" or returned != exited or role in returned:
                raise ValueError(f"unexpected event loop return on line {lineno}")
            print(f"Before {role} closed, last observed PD samples")
            for name in sorted(roles - exited) + ["depot_rom"]:
                key = name if name == "depot_rom" else "html_" + name
                ram, caps, sample = latest[key]
                if not ram or not caps:
                    raise ValueError(f"incomplete measurement for {name}")
                print(f"  {name} {ram} bytes ({ram / 2**20:.2f} MiB), {caps} caps, line {sample}")
            returned.add(role)
        if match := re.search(r'manager\] duo html_(alpha|beta) exited=(-?\d+)', line):
            role, code = match.groups()
            if role not in returned or code != "0":
                raise ValueError(f"unexpected exit on line {lineno}")
            if role not in exited:
                print(f"Parent confirmed {role} exit 0 on line {lineno}")
                exited.add(role)
    if exited != roles:
        raise ValueError(f"missing confirmed exits for {sorted(roles - exited)}")


if __name__ == "__main__":
    check(Path(sys.argv[1]).read_text(errors="replace").splitlines())

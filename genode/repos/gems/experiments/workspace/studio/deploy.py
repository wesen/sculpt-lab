#!/usr/bin/env python3
"""Build and deliver a trusted Studio application over the local QEMU operator socket."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import tempfile

WORKSPACE = Path(__file__).resolve().parents[1]
CAPACITY = 65536  # Channel::capacity, excluding the operator newline


def build_package(application, *, quiet=False):
    with tempfile.TemporaryDirectory() as build:
        package = Path(build) / 'package.json'
        subprocess.run(['node', 'studio/build.mjs', application.resolve(), package],
                       cwd=WORKSPACE, check=True, stdout=subprocess.DEVNULL if quiet else None)
        return json.loads(package.read_text(encoding='utf-8'))


def exchange(path, command):
    payload = json.dumps(command, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    if len(payload) > CAPACITY:
        raise ValueError('request exceeds operator channel')
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(30)
        client.connect(str(path))
        client.sendall(payload + b'\n')
        with client.makefile('rb') as incoming:
            line = incoming.readline(CAPACITY + 1)
    if not line.endswith(b'\n'):
        raise ValueError('missing, incomplete or oversized operator reply')
    return json.loads(line), len(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('socket', type=Path)
    parser.add_argument('application', type=Path)
    parser.add_argument('--reload', action='store_true',
                        help='Replace the active application with a higher version and identical schema')
    args = parser.parse_args()
    data = build_package(args.application)
    op = 'reload' if args.reload else 'install'
    reply, size = exchange(args.socket, dict(op=op, package=data))
    if reply.get('installed') != data['id'] or reply.get('version') != data['version']:
        raise SystemExit('Studio rejected ' + data['id'])
    print('Reloaded' if args.reload else 'Installed', data['id'], 'version', data['version'], 'wire bytes', size)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Build and deliver a trusted Studio application over the local QEMU operator socket."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import tempfile

workspace=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('socket',type=Path)
parser.add_argument('application',type=Path)
parser.add_argument('--reload',action='store_true',help='Replace the active application with a higher version and identical schema')
args=parser.parse_args()
with tempfile.TemporaryDirectory() as build:
    package=Path(build)/'package.json'
    subprocess.run(['node','studio/build.mjs',args.application.resolve(),package],cwd=workspace,check=True)
    data=json.loads(package.read_text())
payload=json.dumps(dict(op='reload' if args.reload else 'install',package=data),ensure_ascii=False,separators=(',',':')).encode()
if len(payload)>65536: raise SystemExit('package exceeds channel')
with socket.socket(socket.AF_UNIX) as client:
    client.settimeout(30)
    client.connect(str(args.socket))
    client.sendall(payload+b'\n')
    reply=json.loads(client.makefile('rb').readline(65536))
    if reply.get('installed')!=data['id'] or reply.get('version')!=data['version']:
        raise SystemExit('Studio rejected '+data['id'])
    print('Reloaded' if args.reload else 'Installed',data['id'],'version',data['version'],'wire bytes',len(payload))

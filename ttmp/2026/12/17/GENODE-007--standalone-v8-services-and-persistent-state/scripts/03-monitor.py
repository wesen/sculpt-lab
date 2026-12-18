"""QEMU HMP actions for the service-only guest. Run in the Genode checkout."""
import argparse
from pathlib import Path
import socket
import subprocess
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("guest", help="second argument passed to 02-boot.sh")
cli.add_argument("actions", nargs="+", help="HMP command, wait:SECONDS or shot:NAME")
args = cli.parse_args()
area = Path.cwd() / "build/js-services"
dest = Path(__file__).resolve().parents[1] / "sources/screenshots"

def complete(s):
    reply = bytearray()
    while not reply.endswith(b"(qemu) "):
        data = s.recv(4096)
        if not data:
            raise RuntimeError("monitor closed")
        reply.extend(data)
    return reply

with socket.socket(socket.AF_UNIX) as s:
    s.connect(str(area / f"svc-{args.guest}.sock"))
    complete(s)
    for action in args.actions:
        if action.startswith("wait:"):
            time.sleep(float(action.split(":", 1)[1]))
            continue
        if action.startswith("shot:"):
            name = action.split(":", 1)[1]
            if Path(name).name != name:
                cli.error("use a filename only")
            dest.mkdir(parents=True, exist_ok=True)
            png = dest / f"{name}.png"
            ppm = area / f"{name}.ppm"
            if png.exists():
                raise FileExistsError(png)
            s.sendall(f"screendump {ppm}\n".encode())
            complete(s)
            subprocess.run(["convert", str(ppm), str(png)], check=True)
            print(png)
            continue
        s.sendall((action + "\n").encode())
        if action == "quit":
            while s.recv(4096):
                pass
            break
        reply = complete(s)
        for line in reply.split(b"\r\n")[1:-1]:
            print(line.decode(errors="replace"))

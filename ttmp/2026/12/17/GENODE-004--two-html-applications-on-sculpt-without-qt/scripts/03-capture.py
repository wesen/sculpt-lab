"""Run from the Genode worktree. Save a settled frame after each HMP command."""
from pathlib import Path
import argparse
import socket
import subprocess
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("kernel", choices=["sel4","hw"])
cli.add_argument("prefix", help="basename in ticket sources/screenshots")
cli.add_argument("--sequence", nargs="+", default=["frame"])
cli.add_argument("--settle", type=float, help="seconds to allow the guest to repaint")
cli.add_argument("--frames", type=Path, default=Path(__file__).resolve().parents[1] / "sources/screenshots")
args = cli.parse_args()
if Path(args.prefix).name != args.prefix:
    cli.error("use a filename prefix")
if args.settle is None and args.sequence != ["frame"]:
    cli.error("supply the observed settling interval for this guest")

root = args.frames.resolve()
root.mkdir(parents=True, exist_ok=True)
def complete(conn):
    reply = bytearray()
    while not reply.endswith(b"(qemu) "):
        data = conn.recv(4096)
        if not data:
            raise RuntimeError("monitor closed")
        reply.extend(data)
    return reply

with socket.socket(socket.AF_UNIX) as conn:
    conn.connect("../native-" + args.kernel + ".sock")
    complete(conn)
    for number, key in enumerate(args.sequence,1):
        frame = root / f"{args.prefix}-{number:02d}-{key}.png"
        if frame.exists():
            raise FileExistsError(frame)
        if key != "frame":
            conn.sendall(f"sendkey {key} 20\n".encode())
            complete(conn)
            time.sleep(args.settle)
        raw = frame.with_suffix(".ppm")
        conn.sendall(f"screendump {raw}\n".encode())
        complete(conn)
        subprocess.run(["convert",str(raw),str(frame)],check=True)
        raw.unlink()
        print(frame.name,flush=True)

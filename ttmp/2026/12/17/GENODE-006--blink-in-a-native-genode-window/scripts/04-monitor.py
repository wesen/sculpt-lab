"""QEMU HMP actions for the Blink guest. Run in the Genode checkout."""
import argparse
from pathlib import Path
import socket
import subprocess
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("guest", help="second argument passed to 03-boot.sh")
cli.add_argument("actions", nargs="+", help="HMP command, text:ASCII, wait:SECONDS or shot:NAME")
cli.add_argument("--frames", type=Path, default=Path(__file__).resolve().parents[1] / "sources/screenshots")
args = cli.parse_args()
area = Path.cwd() / ".."
dest = args.frames.resolve()

# The Sculpt profile includes the en_us map. Hold each key for 20 ms as in
# GENODE-004/scripts/03-capture.py. Use HMP's default 100 ms between starts.
plain = dict(zip("0123456789-=[];'/.,\\` ", "0 1 2 3 4 5 6 7 8 9 minus equal bracket_left bracket_right semicolon apostrophe slash dot comma backslash grave_accent spc".split(),strict=True))
shifted = dict(zip(")!@#$%^&*(_+{}:\"?><|~", list(plain.values())[:-1],strict=True))
def keyname(char):
    if char.isascii() and char.isalpha():
        return "shift-" + char.lower() if char.isupper() else char
    if char in shifted:
        return "shift-" + shifted[char]
    return plain[char]

def expand(actions):
    for action in actions:
        if action.startswith("text:"):
            for char in action[5:]:
                yield f"sendkey {keyname(char)} 20"
                yield "wait:0.1"
        else:
            yield action

def complete(s):
    reply = bytearray()
    while not reply.endswith(b"(qemu) "):
        data = s.recv(4096)
        if not data:
            raise RuntimeError("monitor closed")
        reply.extend(data)
    return reply

with socket.socket(socket.AF_UNIX) as s:
    s.connect(str(area / f"{args.guest}.sock"))
    complete(s)
    for action in expand(args.actions):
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
            ppm.unlink()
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

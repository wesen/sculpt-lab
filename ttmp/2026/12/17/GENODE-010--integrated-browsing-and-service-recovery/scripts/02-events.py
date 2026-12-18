"""Check the integrated guest's startup, replacement, disk restore and link events.

Run with desk02.log desk02cold.log desk03.log. Public content, exact note
text, visible sign-in state and animation still require the original frames.
"""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
for label in ["paired", "cold", "online"]:
    parser.add_argument(label, type=Path)
args = parser.parse_args()


def verify(path, markers, counts):
    lines = path.read_text(errors="replace").split("\n")
    clean = [re.sub(r"\x1b\[[0-9;]*m", "", line).strip() for line in lines]
    print(path.name)
    for marker, expected in counts.items():
        count = sum(marker in line for line in clean)
        if count != expected:
            raise SystemExit(f"{path.name} expected {expected} occurrences of {marker}, saw {count}")
        print(f"{count} occurrences of {marker}")
    position = 0
    for marker in markers:
        for index in range(position, len(clean)):
            if marker in clean[index]:
                position = index + 1
                print(position, clean[index])
                break
        else:
            raise SystemExit(f"{path.name} missing {marker} after line {position}")


start = "web_browser started 1024x932"
paint = "web_browser content frame 1024x932 generation="
folio = "blink Blink first frame"
restored = "restore revision=2 items=1"
recovery = "blink collection revision=2 items=1"
common = {folio: 1, "FATAL:": 0}
services = {f"-> js_{role}] standalone V8": 1 for role in ("monitor", "console", "notices", "store")}

verify(args.paired, [start, paint+"1", "origin=https://genode.org committed=1 net=0",
                     paint+"2", "web_browser offered page bytes=", "committed bytes=211",
                     "blink collection revision=1 items=1", "duo browser bytes=0 caps=1",
                     start, "origin=file:// committed=1 net=0", paint+"1",
                     "committed bytes=242", recovery, "js_console] evaluated seq=1"],
       {**common, **services, start: 2, "web_browser offered page bytes=": 1})
verify(args.cold, [restored, recovery], {**common, **services, start: 1, "committed bytes=": 0})
verify(args.online, ["origin=http://10.0.2.2:35041 committed=1 net=0",
                     "[uplink] dynamic IP config: none", "committed bytes=197",
                     "blink collection revision=1 items=1", "[uplink] dynamic IP config: interface",
                     "origin=http://10.0.2.2:35041 committed=1 net=0",
                     "origin=https://www.amazon.com committed=1 net=0",
                     "origin=https://en.wikipedia.org committed=1 net=0",
                     "web_browser offered page bytes=86",
                     "origin=https://expired.badssl.com committed=1 net=-201"],
       {**common, **services, start: 1})
print("PASS ordered guest events. Read the frames and disk readback separately.")

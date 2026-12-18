"""Keyboard and pointer run for the 1024x768 Folio seL4 image, from the Genode root.

Run setup, inspect the graph and use the store's restart control. Once the
new store has logged its replay, run resume, then shut down and boot the
same overlay again. Use cold for read-only verification on the next boot.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import time

pages = [
    ["https://genode.org/documentation","Genode documentation","Check the GUI session and window layout."],
    ["https://sel4.systems/","The seL4 microkernel","Read the kernel reference before the next boot."],
    ["https://v8.dev/docs/embed","Embedding V8","Trace the call from JavaScript to the native host."],
]
expressions = [
    "items.map(page => page.title)",
    "globalThis.first = items[0].url",
    "edit(first, \"Check keyboard focus and GUI routing.\")",
    "items[0].note",
]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("guest")
parser.add_argument("serial", type=Path)
parser.add_argument("prefix")
parser.add_argument("phase", choices=["setup", "resume", "cold"])
parser.add_argument("--timeout", type=float, required=True, help="operator budget in seconds")
args = parser.parse_args()
here = Path(__file__).resolve().parents[1]
monitor, = here.parent.glob("GENODE-006--*/scripts/04-monitor.py")
start = time.monotonic()


def seen(event):
    # Same polling period as the normal QEMU sendkey interval. Use serial
    # transitions for readiness, not fixed boot or restart timeouts.
    while time.monotonic() < start + args.timeout:
        if event in args.serial.read_text(errors="replace"):
            print(f"{time.monotonic()-start:6.2f}s {event}", flush=True)
            return
        time.sleep(0.1)
    raise SystemExit(f"still waiting for {event}")


def actions(*steps):
    subprocess.run([sys.executable, monitor, "--frames", here / "sources/screenshots",
                    args.guest, *steps], check=True)


def shot(name):
    return "shot:" + args.prefix + "-" + name


# Input gaps and display settling intervals recorded on ws02. These bound
# neither correctness nor readiness. Compare the actual serial transitions.
seen("blink first frame panel")
if args.phase == "setup":
    seen("blink collection revision=0 items=0")
    actions("sendkey f12", "wait:2", shot("empty"))
    for index, (address, title, note) in enumerate(pages, 1):
        actions("sendkey n", "wait:1.6", "text:" + address, "wait:0.4",
                "sendkey tab", "wait:0.5", "text:" + title, "wait:0.5",
                "sendkey tab", "wait:0.6", "text:" + note, "wait:0.5",
                "sendkey tab", "wait:0.5", "sendkey tab", "wait:1.2",
                *([shot("add")] if index == 1 else []),
                "sendkey ret", "wait:3")
        seen(f"blink collection revision={index} items={index}")
    actions("mouse_move -230 -145", "wait:1", shot("library"),
            "sendkey 2", "wait:2", shot("command"))
    for seq, expression in enumerate(expressions, 1):
        actions("text:" + expression, "wait:0.5", "sendkey ret", "wait:2.2")
        seen(f"js_console] evaluated seq={seq}")
        if seq == 3:
            seen("blink collection revision=4 items=3")
    actions(shot("console"), "sendkey tab", "wait:0.6", "sendkey 3",
            "wait:1.5", shot("system"),
            "sendkey 1", "wait:1", "sendkey e", "wait:1", "sendkey end",
            "wait:0.4", "text: Compare it with the console.", "wait:1.5",
            shot("draft"), "sendkey f12", "wait:3", shot("graph"))
    print("Inspect the graph. Use the circular restart control on js_store, then F12.")
elif args.phase == "resume":
    seen("js_store] restore revision=4 items=3")
    seen("js_store] replay revision=4 items=3")
    actions(shot("recovered"), "sendkey tab",
            "wait:0.6", "sendkey tab", "wait:0.9", "sendkey ret", "wait:3")
    seen("blink collection revision=5 items=3")
    actions(shot("saved"), "sendkey 3", "wait:1.5", shot("replacement"))
else:
    seen("js_store] restore revision=5 items=3")
    seen("blink collection revision=5 items=3")
    actions("sendkey f12", "wait:2", shot("cold"),
            "sendkey 2", "wait:2", "text:items.map(i => i.note)",
            "wait:0.5", "sendkey ret", "wait:2.2")
    seen("js_console] evaluated seq=1")
    actions(shot("readback"))

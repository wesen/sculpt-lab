"""Repeat the two-window experiment on a new 1024 x 768 guest in 03-boot.sh."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("guest")
cli.add_argument("serial", type=Path)
cli.add_argument("prefix", help="unused screenshot prefix")
cli.add_argument("--timeout", type=float, required=True, help="operator time budget in seconds")
args = cli.parse_args()
here = Path(__file__).resolve().parent
end = time.monotonic() + args.timeout


def await_record(record):
    # Test records, not sleep durations, decide when to proceed. Poll at the
    # default HMP key duration. Timeouts only bound the operator's wait.
    while time.monotonic() < end:
        if record in args.serial.read_text(errors="replace"):
            return
        time.sleep(0.1)
    raise SystemExit("still waiting for " + record)


def monitor(*actions):
    subprocess.run([sys.executable, here / "04-monitor.py", args.guest, *actions],
                   check=True)


def capture(name):
    return "shot:" + args.prefix + "-" + name


# Replay the pointer deltas recorded in the paired diagnostic runs. The
# Sculpt pointer starts at (512,384) and the PS/2 filter applies acceleration.
# Input spacings and waits for the display come from those captures.
click = ["wait:0.4","mouse_button 1","wait:0.18","mouse_button 0","wait:1.4"]
await_record("blink first frame alpha")
await_record("blink first frame beta")
monitor("sendkey f12", "wait:1.6", capture("initial"),
        "mouse_move -112 114", "wait:0.35", "mouse_move 35 -35", "wait:0.35",
        "mouse_move -15 15", *click)
await_record("submit Alpha count=42 amount=1")
monitor(capture("pointer"), "sendkey ret", "wait:1.3")
await_record("submit Alpha count=43 amount=1")
monitor("sendkey shift-tab", "wait:0.6", "sendkey ctrl-a", "wait:0.4",
        "sendkey 7", "wait:0.8", "sendkey ret", "wait:1.4")
await_record("submit Alpha count=50 amount=7")
monitor("mouse_move 185 0", *click, "sendkey ret", "wait:1.5")
await_record("submit Beta count=110 amount=10")
monitor(capture("both"), "sendkey ctrl-q")
await_record("duo html_beta exited=0")
monitor(capture("closed"), "mouse_move -185 0", *click)
await_record("submit Alpha count=57 amount=7")
monitor("sendkey ret", "wait:2")
await_record("submit Alpha count=64 amount=7")
monitor(capture("surviving"))
subprocess.run([sys.executable, here / "05-check.py", args.serial], check=True)

"""Compare the exact client rectangles of the recorded 1024x768 run."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent.parent / "sources" / "screenshots"


def differences(kernel, before, after, left):
    def frame(number):
        path, = root.glob(f"{kernel}-final-{number:02d}-*.png")
        return f"{path}[464x480+{left}+140]"

    result = subprocess.run(
        ["compare", "-metric", "AE", frame(before), frame(after), "null:"],
        capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr)
    return int(result.stderr)


def check(kernel):
    changed = []
    for before in range(1, 8):
        pixels = [differences(kernel, before, before + 1, x) for x in (24, 536)]
        names = [name for name, count in zip(("alpha", "beta"), pixels) if count]
        print(f"{kernel} {before}->{before + 1}: {pixels} changed pixels, {names}")
        changed.append(names)
    first, = changed[0]
    second = "beta" if first == "alpha" else "alpha"
    # Enter, switch, Enter, switch back, close, Enter, close.
    expected = [[first], [], [second], [], [first], [second], [second]]
    if changed != expected:
        raise ValueError(f"unexpected client changes, expected {expected}")


if __name__ == "__main__":
    check(sys.argv[1])

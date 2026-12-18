"""Pair the Genode browser's serial navigation and surface records in order."""
import argparse
from pathlib import Path
import re


def check(log, expected, desktop):
    clean = re.sub(r"\x1b\[[0-9;]*[mK]", "", log).splitlines()
    for marker in ("Booting all finished, dropped to user space", "Genode sculpt-"):
        record = next((line for line in clean if marker in line), None)
        if record is None:
            raise ValueError(f"Missing guest marker {marker}")
        print(record)
    # Window::area in src/app/web_browser/main.cc, less Toolbar::kHeight.
    viewport = "1024x932" if desktop else "960x580"
    generation = 0
    started = False
    pending = None
    observed = []
    samples = []
    for line in clean:
        if sample := re.search(r"\bbrowser bytes=(\d+) caps=(\d+)", line):
            samples.append(tuple(map(int, sample.groups())))
        if "-> browser]" not in line:
            continue
        if "FATAL" in line or "Assertion failed" in line:
            raise ValueError(line)
        if result := re.search(r"web_browser stopped, result=(-?\d+)", line):
            if int(result[1]) != 0:
                raise ValueError(line)
        if "web_browser started" in line:
            if started or f"{viewport} single process, temporary profile" not in line:
                raise ValueError(line)
            started = True
            print(line)
        elif nav := re.search(r"web_browser navigation origin=(\S+) committed=(\d+) net=(-?\d+)", line):
            if not started:
                raise ValueError("Navigation preceded browser startup")
            origin, committed, net = nav.groups()
            generation += 1
            pending = None
            if net != "0":
                observed.append("error:" + origin)
            elif committed == "1":
                pending = origin
            print(line)
        elif frame := re.search(r"web_browser content frame (\d+x\d+) generation=(\d+)", line):
            # A generation-zero image can be the initial blank surface.
            if frame[1] != viewport or int(frame[2]) != generation:
                raise ValueError(line)
            if pending is not None:
                observed.append(pending)
                pending = None
                print(line)
    if samples:
        print("Separate sampled peaks, bytes and caps", max(b for b, _ in samples),
              max(c for _, c in samples))
    if not started:
        raise ValueError("Browser startup marker missing")
    remaining = iter(observed)
    for event in expected:
        if event not in remaining:
            raise ValueError(f"Expected {event} in order. Observed {observed}")
    print("Verified ordered surface or network-error records", *expected)
    print("Review the corresponding screenshots for document contents and input.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="check the integrated desktop viewport")
    parser.add_argument("log", type=Path, help="serial output of one browser instance")
    parser.add_argument("events", nargs="*", default=["file://"],
                        help="origins of expected surfaces, or error:ORIGIN for a failed request")
    args = parser.parse_args()
    check(args.log.read_text(errors="replace"), args.events, args.desktop)

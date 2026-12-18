"""Compact the replay and benchmark outputs. Run with Python 3 and Pillow."""
import argparse
import csv
from pathlib import Path
import re
import shutil


from PIL import Image

out = Path(__file__).resolve().parents[1] / "sources"
logs = out / "local"


def save(name, rows):
    with (out / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def compare(tags):
    boots, events, hashes = [], [], {}
    for tag in tags:
        run = logs / "costs" / tag
        log = (logs / (tag + ".out")).read_text()
        serial = (run / "serial.log").read_text(errors="replace")
        assert '"GET / HTTP/1.1" 200' in log and re.search(
            r"probe nav=[1-9]\d* event=finish .*committed=1 error=0 net=0 http=200", serial
        ), tag
        elapsed, cpu = re.search(r"ready_observed_s ([\d.]+) cpu_s ([\d.]+)", log).groups()
        with (run / "events.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert [r["key"] for r in rows] == list("12345"), tag
        boots.append(dict(run=tag, profile=rows[0]["pass"], ready_s=elapsed,
                          qemu_cpu_s=cpu, sha256=log.split()[0]))
        for row in rows:
            assert hashes.setdefault(row["key"], row["rgb_sha256"]) == row["rgb_sha256"], tag
            events.append(dict(run=tag, **row))
    assert {r["profile"] for r in boots} == {"stock", "atlas"}
    save("desktop-boots.csv", boots)
    save("desktop-events.csv", events)


def replay(tag, recovery):
    directory = out / "screenshots"
    directory.mkdir(exist_ok=True)
    for mode, shots in (
        ("full", "desktop menu search outline drawing hidden restored raised clip overlap mark clear closed"),
        ("css", "desktop"),
        ("recovery", "pad-back shell-back"),
    ):
        stem = (recovery if mode == "recovery" else tag) + mode
        serial = (logs / (stem + ".serial")).read_text(errors="replace")
        serial = re.sub(r"\x1b\[[0-9;]*m", "", serial)
        lines = [line.rstrip() for line in serial.splitlines()
                 if re.search(r"DESK |SKETCH |heartbeat|restarting| -> pad\] exited", line)]
        if mode == "full":
            for text in ("SKETCH accepted", "SKETCH pen 250,216", "SKETCH clear", "SKETCH close"):
                assert text in serial, text
        if mode in ("full", "css"):
            with Image.open(logs / (stem + "-desktop.png")) as im:
                colors = [im.getpixel((x, 60)) for x in (700, 1400)]
                print(stem, "Web/Folio title fills", colors)
                assert ((40, 89, 78) if mode == "full" else (112, 63, 81)) in colors
        if mode == "recovery":
            before, after = serial.split("DESK JS stall test")
            ids = re.findall(r"DESK registered pad -> id=(\d+)", before)
            assert "SKETCH stall test" in before and len(set(ids)) == 2
            assert "DESK shell ready" in after
            for app in ("web", "folio"):
                match = re.search(r"DESK mounted " + app + r" id=\d+", before)
                assert match and match[0] in after
        (out / (mode + ".serial")).write_text("\n".join(lines) + "\n")
        for shot in shots.split():
            label = "css" if mode == "css" else shot
            shutil.copyfile(logs / f"{stem}-{shot}.png", directory / f"genode-019-{label}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="11-trials run prefix")
    parser.add_argument("runs", nargs="+", help="08-compare run names in order")
    parser.add_argument("--recovery", help="prefix for a separate restart trial")
    args = parser.parse_args()
    compare(args.runs)
    replay(args.tag, args.recovery or args.tag)

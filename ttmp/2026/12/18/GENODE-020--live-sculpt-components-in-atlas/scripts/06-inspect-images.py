"""Compare the two GENODE-020 lab images. Reads only local, trusted regular files."""
import gzip
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TICKET = Path(__file__).resolve().parents[1]
SERIAL = (TICKET / "sources/efi20.serial").read_text()
RANGE = re.search(r"Reserved memory ([0-9a-f]+)\+([0-9a-f]+) type=", SERIAL)
base, length = (int(value, 16) for value in RANGE.groups())
stop = base + length


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def extract(image, n, target):
    info = run("sgdisk", "-i", str(n), image).decode()
    start = int(re.search(r"First sector: (\d+)", info)[1])
    count = int(re.search(r"Partition size: (\d+)", info)[1])
    print("partition", n, "first", start, "sectors", count)
    run("dd", f"if={image}", f"of={target}", "bs=1M", "iflag=skip_bytes,count_bytes",
        f"skip={start*512}", f"count={count*512}", "status=none")
    assert target.stat().st_size == count * 512


def digest(name, data):
    print(name, len(data), sha256(data).hexdigest())


def inspect(image, work):
    assert image.is_file()
    print("image", image.name, image.stat().st_size, run("sha256sum", image).split()[0].decode())
    efi, fs, elf = work / "esp.fat", work / "genode.ext2", work / "boot.elf"
    extract(image, 2, efi)
    extract(image, 3, fs)
    for binary in ["bootia32", "bootx64"]:
        name = f"efi/boot/{binary}.efi"
        app = run("7z", "x", "-so", efi, name)
        assert app[:2] == b"MZ"
        digest(name, app)

    def read(name):
        data = run("debugfs", "-R", "cat " + name, fs)
        if not data:
            raise ValueError("empty or missing: " + name)
        digest(name, data)
        return data

    print(read("/boot/grub/grub.cfg").decode().strip())
    read("/boot/bender")
    for app in ["desktop_shell", "html_wm", "web_browser", "blink_window", "sketch"]:
        name = "wm" if app == "html_wm" else app
        read(f"/depot/lab/bin/x86_64/{app}/local/{name}")
    read("/depot/lab/raw/desktop_shell/local/index.html")
    decoded = gzip.decompress(read("/boot/image-hw.elf.gz"))
    digest("decompressed ELF", decoded)
    elf.write_bytes(decoded)
    overlaps = []
    for line in run("readelf", "-lW", elf).decode().splitlines():
        fields = line.split()
        if not fields or fields[0] != "LOAD":
            continue
        addr, disk, size = (int(v, 16) for v in fields[3:6])
        end = addr + size
        overlap = max(0, min(end, stop) - max(addr, base))
        overlaps.append(overlap)
        print(f"LOAD [{addr:#x}, {end:#x}) file={disk} memory={size} overlap={overlap}")
    assert overlaps
    print()
    return sum(overlaps)


if __name__ == "__main__":
    original, relocated = map(Path, sys.argv[1:])
    print(f"Bender range [{base:#x}, {stop:#x})")
    with tempfile.TemporaryDirectory() as tmp:
        counts = (inspect(original, Path(tmp)), inspect(relocated, Path(tmp)))
        if counts != (length, 0):
            raise ValueError(f"unexpected overlap totals: {counts}")

"""Audit the actual service disk, after shutting QEMU down for overlay reads."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("image", type=Path, help="Build .img or closed persistent .qcow2")
args = cli.parse_args()
area = Path("build/js-services")
image = args.image
saved = image.suffix == ".qcow2"
qt = re.compile(r"(^|[/_.-])(lib)?(qt|qgenode|qweb|qml|qquick|falkon)", re.I)

def output(*args):
    return sp.check_output(args, text=True)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

with TemporaryDirectory(dir=area) as tmpdir:
    tmp = Path(tmpdir)
    if saved:
        sp.run(["qemu-img", "check", image], check=True)
        sp.run(["qemu-img", "convert", "-f", "qcow2", "-O", "raw", image, tmp/"raw"], check=True)
        image = tmp/"raw"
    part = output("sgdisk", "-i", "3", image)
    start = int(re.search(r"First sector: (\d+)", part)[1])
    length = int(re.search(r"Partition size: (\d+)", part)[1])
    volume = tmp/"partition"
    sp.run(["dd", f"if={image}", f"of={volume}", "bs=1M", "iflag=skip_bytes,count_bytes",
            f"skip={start*512}", f"count={length*512}", "status=none"], check=True)
    print(output("debugfs", "-R", "stats", volume).split("Filesystem UUID:")[0].strip())
    if saved:
        path = "/recall/js_store/recall/collection.json"
        data = sp.check_output(["debugfs","-R","cat " + path,volume])
        record = json.loads(data)
        assert record == {"revision":2, "ack":{"generation":"guest-fixture","seq":2},
            "items":[{"url":"https://example.org/reference?a=7&b=9",
                      "title":"V8 & Sculpt <field guide> π","note":"Desk “one”\n<note> & 'two' λ"}]}
        print("Verified persisted fixture", path, len(data), "bytes", hashlib.sha256(data).hexdigest())
    else:
        print("Base image SHA-256", digest(image))
        sp.run(["debugfs", "-R", f"rdump /depot {tmp}", volume], check=True)
        count = elfs = 0
        for f in sorted((tmp/"depot").rglob("*")):
            rel = f.relative_to(tmp)
            if qt.search(str(rel)):
                raise RuntimeError(f"Unexpected Qt path {rel}")
            if not f.is_file():
                continue
            if "/bin/x86_64/" in str(rel) or str(rel).startswith("depot/lab/"):
                if digest(f) != digest(area/rel):
                    raise RuntimeError(f"Readback mismatch {rel}")
                count += 1
            with f.open("rb") as stream:
                if stream.read(4) != b"\x7fELF":
                    continue
            elfs += 1
            deps = re.findall(r"\(NEEDED\).*?\[(.*?)\]", output("readelf","-d",f))
            if any(qt.search(dep) for dep in deps):
                raise RuntimeError(f"Unexpected Qt dependencies {rel}")
            if f.name == "js_service":
                assert set(deps) == {"ld.lib.so","libm.lib.so","libc.lib.so","stdcxx.lib.so"}
                print("js_service", digest(f), "NEEDED", *deps)
        assert (tmp/"depot/lab/bin/x86_64/js_service/local/js_service").is_file()
        for role in ("store","notices","monitor","console","probe"):
            raw = tmp/f"depot/lab/raw/js_{role}/local"
            assert (raw/"role").read_text() == role
            assert (raw/"service.js").stat().st_size
            config = (raw/"service.config").read_text()
            assert ("recall -> /" in config) == (role == "store")
            for label in ("role", "service.js"):
                assert re.search(rf"\+ rom {re.escape(label)}\s*\| binary: no", config)
            original = Path("repos/gems/experiments/js_services/raw")
            expected = (original/f"{role}.js").read_bytes()
            if role in ("store", "console"):
                expected = (original/"protocol.js").read_bytes() + expected
            assert (raw/"service.js").read_bytes() == expected
        print("Verified staged files", count, "ELF audits", elfs)

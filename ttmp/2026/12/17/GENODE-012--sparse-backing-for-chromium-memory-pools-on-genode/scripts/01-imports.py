"""Selected libc imports in the four files read back from one Sculpt image.

Invoke in the source root and supply the tool/check-sculpt-image SHA256 manifest.
Package archives determine the libc ROM, as multiple publishers ship that name.
This is a dynamic-link inventory. It does not count executions or all POSIX uses.
"""
from pathlib import Path
import argparse
import hashlib
import subprocess

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("manifest", type=Path)
args = cli.parse_args()
entries = {Path(path): digest for digest, path in
           (line.split(maxsplit=1) for line in args.manifest.read_text().splitlines())}


def symbols(path, imported):
    with path.open("rb") as elf:
        digest = hashlib.file_digest(elf, "sha256").hexdigest()
    if entries.get(path) != digest:
        raise SystemExit(f"Manifest mismatch for {path}")
    print(digest, path)
    table = subprocess.check_output(["readelf", "--dyn-syms", "--wide", path], text=True)
    return {cols[7] for line in table.splitlines() if len(cols := line.split()) >= 8
            and cols[4] in ("GLOBAL", "WEAK") and (cols[6] == "UND") == imported}


groups = {
    "memory": "mmap munmap madvise mprotect",
    "threads": "pthread_create pthread_mutex_lock pthread_cond_wait pthread_key_create",
    "clock": "clock_gettime nanosleep",
    "files": "open fstat read write fcntl pipe",
    "events": "poll select kqueue kevent",
    "network": "socket connect recvmsg getaddrinfo",
    "process": "fork setrlimit sysctl dlopen",
}
print("Dynamic imports also exported by the routed Genode libc. No call counts.")
libc = Path("depot/cproc/bin/x86_64/libc/2026-10-27-a/libc.lib.so")
exports = symbols(libc, False)
for target, package in (("web_browser", "desk_browser"), ("blink_window", "desk_folio"),
                        ("js_service", "js_store")):
    archives = (Path("depot/lab/pkg") / package / "local/archives").read_text().splitlines()
    assert [item for item in archives if "/src/libc/" in item] == ["cproc/src/libc/2026-10-27-a"]
    imports = symbols(Path("depot/lab/bin/x86_64") / target / "local" / target, True)
    print(package, "unique dynamic imports", len(imports),
          "matching libc exports", len(exports & imports))
    for kind, names in groups.items():
        selected = [name for name in names.split() if name in exports & imports]
        if selected:
            print(" ", kind, *selected)

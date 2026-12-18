"""Add Chromium Headless and its omitted sources to the private Genode overlay."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
VERSION = "122.0.6261.171"
PHONE = "140dfeb81b753388e8a672900fb7a971e9a0d362"  # Chromium DEPS
PHONE_ROOT = "third_party/libphonenumber"
PHONE_DIST = PHONE_ROOT + "/dist"
# Gitiles stamps freshly generated archives with the download time. Pin the
# sorted filenames and file contents instead. The byte counts bound extraction
# to the actual uncompressed size of the source files covered by each hash.
SOURCES = {
    "components/invalidation": (342220, "4beca51a48be3581753edcb4f055cb1da758c861a42633170de172baded3cc98"),
    "components/omnibox/common": (33834, "078c9434fccf5601cf48d91ae68d338203594c9ae806f4f048ae27c557df3e1b"),
    "components/policy/resources": (25232503, "44e1fc82227129559f1eab457b2492c9f4b152b80af1d2ec70075c26d7450b37"),
    "components/sync": (4559507, "be37e7924dce64df78296414ec5d5a6f81206f56dd58e4cf4c876c8380354751"),
    "components/translate": (1331379, "f1fbd6619e383e964d6c601ba9b77f1ad799a1415781675a269b7ca27de44e3d"),
    # Chromium supplies phonenumber_api.h, the DEPS checkout supplies its implementation.
    PHONE_ROOT: (453, "0d1b3222a9467fe2f6804b63006dae2dce29716c726f5be6b1408d2c39de2024"),
    PHONE_DIST: (3438528, "dae7160eda74ae3cfdeabb99ee819998286f50cf6fe4cebb11ba895e7ba32a57"),
}


def verified_members(package, archive):
    remaining, expected = SOURCES[package]
    files = {}
    with tarfile.open(archive, "r|gz") as tar:
        for entry in tar:
            if entry.isdir():
                continue
            name = entry.name
            if package == PHONE_ROOT and name != "phonenumber_api.h":
                continue
            if package == PHONE_DIST and not (
                name.startswith("cpp/src/") or name in (
                    "resources/phonemetadata.proto", "resources/phonenumber.proto", "LICENSE")
            ):
                continue
            if (not entry.isfile() or Path(name).is_absolute() or ".." in Path(name).parts
                    or name in files or not 0 <= entry.size <= remaining):
                raise ValueError(f"Unexpected archive member {name!r} in {package}")
            remaining -= entry.size
            files[name] = tar.extractfile(entry).read()
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
    if remaining or digest.hexdigest() != expected:
        raise ValueError(f"Source mismatch for {package}: SHA-256 {digest.hexdigest()}")
    print(f"{package} {len(files)} verified files, SHA-256 {expected}", flush=True)
    return files


def fetch(package, downloads):
    base = "https://chromium.googlesource.com/"
    if package == PHONE_DIST:
        url = f"{base}external/libphonenumber/+archive/{PHONE}.tar.gz"
        name = "libphonenumber"
    else:
        url = f"{base}chromium/src/+archive/refs/tags/{VERSION}/{package}.tar.gz"
        name = package.removeprefix("components/").replace("/", "-")
    archive = downloads / (name + ".tar.gz")
    if archive.is_file():
        return verified_members(package, archive)
    with tempfile.TemporaryDirectory(dir=downloads) as scratch:
        pending = Path(scratch) / archive.name
        # Gitiles returned transient 503s for two archives during initial fetch.
        subprocess.run(["curl", "-q", "-fsS", "--retry", "2", "-o", pending, url], check=True)
        files = verified_members(package, pending)
        pending.replace(archive)
        return files


def private_directory(path):
    if path.is_symlink():
        raise ValueError(f"Refusing to write through {path}")
    path.mkdir(exist_ok=True)


def browser_links(source: Path, work: Path) -> dict[Path, Path]:
    """Return extra links for blink/configure.py. Existing port files win."""
    if PHONE not in (source / "DEPS").read_text():
        raise ValueError("Chromium DEPS does not match this libphonenumber revision")
    private_directory(work)
    downloads = work / "downloads"
    private_directory(downloads)
    extra = work / "sources"
    private_directory(extra)
    links = {Path("genode_browser"): HERE / "gn"}
    created = set()
    for package in SOURCES:
        files = fetch(package, downloads)
        for name, data in files.items():
            path = Path(package) / name
            dest = extra / path
            original = source / path
            # A probe may start from a common tree which already links our
            # own verified files. Preserve the same directory layout on rerun.
            if original.exists() and not (dest.exists() and original.samefile(dest)):
                continue
            for parent in reversed(path.parents):
                if parent not in created:
                    private_directory(extra / parent)
                    created.add(parent)
            if dest.is_symlink():
                raise ValueError(f"Unexpected source symlink {dest}")
            if not dest.exists():
                with dest.open("xb") as file:
                    file.write(data)
            elif dest.read_bytes() != data:
                raise ValueError(f"Modified extracted source {dest}")
            links[path] = dest
    print(f"Adding {len(links)-1} omitted source files to the browser graph", flush=True)
    return links


def prepare(source, work):
    """Make an independent overlay for a GN probe without touching the parent."""
    tree = work / "tree"
    links = browser_links(source, work)
    dirs = {parent for path in links for parent in path.parents}
    for rel in sorted(dirs):
        private_directory(tree / rel)
        if (source / rel).is_dir():
            for item in (source / rel).iterdir():
                child = rel / item.name
                if child not in dirs and child not in links:
                    links[child] = item
    for path, target in links.items():
        dest = tree / path
        if not dest.is_symlink():
            dest.symlink_to(target)
        if dest.readlink() != target:
            raise ValueError(f"Unexpected link {dest}")
    return tree


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="existing Chromium overlay")
    parser.add_argument("--work", type=Path, required=True, help="private build directory")
    args = parser.parse_args()
    print(prepare(args.source.resolve(strict=True), args.work.absolute()))

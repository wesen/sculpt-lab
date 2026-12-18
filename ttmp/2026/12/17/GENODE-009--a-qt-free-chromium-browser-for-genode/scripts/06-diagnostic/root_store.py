"""Check the pinned GN root-store outputs and their public DER blobs in Genode ELFs."""
from pathlib import Path
import argparse
import hashlib
import mmap
import re


def read_store(out):
    for path, flags in (
            ("crypto/crypto_buildflags.h", {"USE_NSS_CERTS": 1}),
            ("net/net_buildflags.h", {"CHROME_ROOT_STORE_ONLY": 1,
                                      "CHROME_ROOT_STORE_OPTIONAL": 0,
                                      "CHROME_ROOT_STORE_SUPPORTED": 1})):
        header = (out / "gen" / path).read_text()
        for flag, expected in flags.items():
            assert f"#define BUILDFLAG_INTERNAL_{flag}() ({expected})" in header
            print(flag, expected)
    store = out / "gen/net/data/ssl/chrome_root_store/chrome-root-store-inc.cc"
    print("Chrome Root Store generated SHA-256", hashlib.sha256(store.read_bytes()).hexdigest())
    return store.read_text()


def certificates(store):
    print("Chrome Root Store version", re.search(r"kRootStoreVersion = (\d+);", store)[1])
    certs = {}
    for name, body in re.findall(r"constexpr uint8_t (kChromeRootCert\d+)\[\] = \{([^}]*)\};", store):
        octets = re.findall(r"0x([0-9a-f]+)u", body)
        assert "".join("0x" + token + "u," for token in octets).rstrip(",") == body.rstrip(",")
        certs[name] = bytes(int(token, 16) for token in octets)
    published = re.findall(r"^\s*\{(kChromeRootCert\d+)\b", store, flags=re.MULTILINE)
    assert certs and len(set(certs.values())) == len(certs)
    assert set(published) == certs.keys() and len(published) == len(certs)
    print("Distinct published DER certificates", len(certs))
    return certs


def check(binary, certs):
    with binary.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as elf:
        assert elf[:4] == b"\x7fELF", binary
        missing = [name for name, der in certs.items() if elf.find(der) < 0]
        assert not missing, missing
        print(binary, "size", len(elf), "sha256", hashlib.sha256(elf).hexdigest())
        print("Complete DER encodings present in file", len(certs))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("binaries", type=Path, nargs="+")
    opts = args.parse_args()
    legacy = Path("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/"
                  "qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
    print("Captured graph")
    store = read_store(legacy)
    print("Clean graph")
    assert read_store(Path("build/blink/out")) == store
    certs = certificates(store)
    for binary in opts.binaries:
        check(binary, certs)
    print("Byte presence does not identify the trust anchor used for any individual request.")

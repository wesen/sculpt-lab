"""Check the extracted checkout against the pinned Git blobs from sculpt-lab/source."""
import hashlib
import os
from pathlib import Path
import subprocess

ticket = Path(__file__).resolve().parents[1]
local = ticket / "sources/local"
pin = (local / "revision").read_text().strip()
assert f"pin={pin}\n" in (ticket / "scripts/02-bootstrap.sh").read_text()
work = local / "work"
overlay = work / "repos/gems/experiments/blink/patches/third_party/openscreen/src/platform/base/error.h.patch"
assert overlay.read_bytes() == (ticket / "scripts/openscreen.patch").read_bytes()
phone = work / "repos/gems/experiments/blink/patches/third_party/libphonenumber/BUILD.gn.patch"
assert phone.read_bytes() == (ticket / "scripts/libphonenumber.patch").read_bytes()
distiller = work / "repos/gems/experiments/blink/patches/components/resources/components_resources.grd.patch"
assert distiller.read_bytes() == (ticket / "scripts/distiller.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/content/browser/browser_main_loop.h.patch").read_bytes() == (ticket / "scripts/speech-guard.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/password_manager/core/browser/sync_credentials_filter.cc.patch").read_bytes() == (ticket / "scripts/signin-namespace.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/common/unique_ids.h.patch").read_bytes() == (ticket / "scripts/field-id.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/browser/BUILD.gn.patch").read_bytes() == (ticket / "scripts/autofill-jumbo.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/browser/strike_databases/strike_database_base.h.patch").read_bytes() == (ticket / "scripts/autofill-strike.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/browser/data_model/autofill_i18n_api.cc.patch").read_bytes() == (ticket / "scripts/autofill-body.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/browser/data_model/autofill_i18n_api.h.patch").read_bytes() == (ticket / "scripts/autofill-header.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/autofill/core/browser/autofill_client.h.patch").read_bytes() == (ticket / "scripts/autofill-client.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/resources/components_scaled_resources.grd.patch").read_bytes() == (ticket / "scripts/autofill-resources.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/search_engines/search_engine_choice/search_engine_choice_service.h.patch").read_bytes() == (ticket / "scripts/search_engine_choice_service.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/dom_distiller/core/url_utils.h.patch").read_bytes() == (ticket / "scripts/url_utils.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/bookmarks/browser/uuid_index.h.patch").read_bytes() == (ticket / "scripts/uuid_index.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/plus_addresses/plus_address_types.h.patch").read_bytes() == (ticket / "scripts/plus_address_types.patch").read_bytes()
assert (work / "repos/gems/experiments/blink/patches/components/assist_ranker/ranker_example_util.cc.patch").read_bytes() == (ticket / "scripts/ranker_example_util.patch").read_bytes()
entries = subprocess.check_output(["git", "ls-tree", "-r", "-z", pin]).split(b"\0")
checked = 0
for entry in filter(None, entries):
    meta, name = entry.split(b"\t", 1)
    mode, kind, digest = meta.split()
    path = work / os.fsdecode(name)
    if kind != b"blob":
        raise SystemExit(f"Expected a Git blob at {path}")
    if mode == b"120000":
        data = os.fsencode(os.readlink(path))
    else:
        if path.is_symlink() or bool(path.stat().st_mode & 0o111) != (mode == b"100755"):
            raise SystemExit(f"Wrong file mode at {path}")
        data = path.read_bytes()
    sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest().encode()
    if sha != digest:
        raise SystemExit(f"Git blob mismatch at {path}")
    checked += 1
print(pin, checked, "tracked entries matched")

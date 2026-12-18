"""Exercise web_browser/build in a disposable depot, using a tiny link fixture.

Run from the Genode source root, passing the directory with the three packs.
The main, SDK, thin archive format and package scripts are real. A tiny
browser_main replaces Chromium. This never creates or boots a guest image.
"""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import tempfile

source = Path.cwd().resolve()
ticket = Path(__file__).resolve().parents[2]
lab = source / "build/headless-lab"
packs = Path(sys.argv[1]).resolve(strict=True)
browser = Path("repos/gems/experiments/web_browser")
cross = "build/utils/usr/local/genode/tool/25.05/bin/genode-x86-"
with tempfile.TemporaryDirectory(dir=lab) as tmp:
    root = Path(tmp)
    gn = root / "build/blink/out"
    depot = root / "depot"
    for name in ["tool", "build/utils", "build/venv", "depot/cproc/api"]:
        link = root / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(source / name)
    app = root / browser
    shutil.copytree(source / browser, app)
    fonts = browser.parent / "blink/raw/fonts.conf"
    (root / fonts).parent.mkdir(parents=True)
    shutil.copy(source / fonts, root / fonts)
    generator = gn / "obj/genode_browser"
    generator.mkdir(parents=True)
    rule = generator / "browser.ninja"

    def expect_failure(message):
        run = subprocess.run([app / "build"], cwd=root, capture_output=True, text=True)
        assert run.returncode and message in run.stderr, run
        print("Rejected", message)
    expect_failure("Run blink/configure.py --browser")
    rule.write_text("defines = -DTOOLKIT_QT\n")
    expect_failure("Unexpected Qt configuration")
    assert not (depot / "lab/bin").exists()

    print("Private package check with synthetic browser_main and the real native wrapper.")
    (gn / "smoke.cc").write_text(
        'struct Browser_view;\nextern "C" int browser_main(const Browser_view *) { return 0; }\n')
    (gn / "build.ninja").write_text("subninja obj/genode_browser/browser.ninja\n")
    rule.write_text(f"""rule cxx
  command = {root / cross}g++ -fPIC -ffunction-sections -std=gnu++20 -c $in -o $out
rule alink
  command = {root / cross}ar -T -r -c -s -D $out $in
rule pack
  command = cp $in $out
build smoke.o: cxx smoke.cc
build obj/genode_browser/libbrowser.a: alink smoke.o
build genode_browser$:browser: phony obj/genode_browser/libbrowser.a
build headless_lib_data.pak: pack {packs}/headless_lib_data.pak
build headless_lib_strings.pak: pack {packs}/headless_lib_strings.pak
build icudtl.dat: pack {packs}/icudtl.dat
""")
    # A prior diagnostic may have populated the local publisher already.
    output = depot / "lab/bin/x86_64/web_browser/local"
    output.mkdir(parents=True)
    (output / "web_browser").write_bytes(b"previous package\n")
    subprocess.run([app / "build"], cwd=root, check=True)
    assert (generator / "libbrowser.a").read_bytes().startswith(b"!<thin>\n")
    assert (output / "web_browser").read_bytes().startswith(b"\x7fELF")
    print("Thin archive linked and replaced an earlier file in the private publisher.")
    assert output.with_suffix(".hash").is_file()
    assert not output.with_suffix(".build").exists()
    assert not (depot / "lab/dbg/x86_64/web_browser/local").exists()
    print("Archive rule installed ELF and hash, cleaned the temporary Genode build.")
    for name in ["headless_lib_data.pak", "headless_lib_strings.pak", "icudtl.dat"]:
        raw = depot / "lab/raw/web_browser/local" / name
        assert raw.read_bytes() == (packs / name).read_bytes()
        print(name, raw.stat().st_size, hashlib.sha256(raw.read_bytes()).hexdigest())
    subprocess.run([sys.executable, "-B", ticket / "scripts/03-browser-package.py",
                    "--app", app, "--depot", depot], cwd=source, check=True)
    print("Private package audit passed. No live GN or depot directories were written.")

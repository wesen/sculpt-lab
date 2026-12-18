"""Verify generated header ordering in a private GN directory. No compilation.

Run from the Genode source root after blink/configure.py --browser.
The preparation step must already have downloaded the pinned inputs.
"""
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

root = Path.cwd().resolve()
base = root / 'build/native-v8'
live = root / 'build/blink'
lab = root / 'build/headless-lab'
experiments = root / 'repos/gems/experiments'
blink = experiments / 'blink'
prepare = runpy.run_path(str(experiments / 'web_browser/prepare.py'))
phone = Path('third_party/libphonenumber/phonenumber_api.h')
overrides = prepare['browser_links'](base / 'chromium', lab)
header = overrides[phone]
print('Verified API header bytes', header.stat().st_size,
      'SHA-256', hashlib.sha256(header.read_bytes()).hexdigest())
assert (phone.parent / 'dist/cpp/src/phonenumbers/phonenumberutil.h') in overrides
print('Chromium API and DEPS implementation are both present')

def build_line(manifest, target):
    return next(line.split() for line in (out / manifest).read_text().splitlines()
                if line.startswith('build ' + target + ': '))

with tempfile.TemporaryDirectory(dir=lab) as work:
    tree = Path(work) / 'tree'
    out = Path(work) / 'out'
    # Keep the common overlay's libraries and generator links. Recreate private
    # parents only for the two build files and the single restored source.
    patches = [Path('content/common/BUILD.gn'), Path('services/on_device_model/BUILD.gn')]
    special = set(patches) | {phone}
    directories = {p for item in special for p in item.parents}
    for folder in sorted(directories):
        (tree / folder).mkdir()
        for source in (live / 'tree' / folder).iterdir():
            rel = folder / source.name
            if rel not in special and rel not in directories:
                (tree / rel).symlink_to(source)
    (tree / phone).symlink_to(header)
    for name in patches:
        change = blink / 'patches' / name.with_suffix('.gn.patch')
        subprocess.run(['patch', '--batch', '--fuzz=0', '-o', tree / name,
                        base / 'chromium' / name, change], check=True)
    subprocess.run([base / 'gn/gn', 'gen', out, '--threads=1', f'--root={tree}',
                    f'--dotfile={blink}/gn/engine.gn', f'--script-executable={sys.executable}',
                    '--args=' + (live / 'out/args.gn').read_text()], check=True)
    sandbox = 'obj/content/common/sandbox_support_linux'
    consumer = sandbox + '/zygote_communication_linux.o'
    assert sandbox + '.inputdeps.stamp' in build_line(sandbox + '.ninja', consumer)
    stamp = 'obj/content/common/buildflags.stamp'
    assert stamp in build_line(sandbox + '.ninja', sandbox + '.inputdeps.stamp')
    assert 'gen/content/common/buildflags.h' in build_line('toolchain.ninja', stamp)
    print('Ordered', consumer, 'via', stamp, 'to gen/content/common/buildflags.h')
    autofill = 'obj/components/autofill/core/browser/browser'
    stamp = 'obj/third_party/libphonenumber/proto_gen.stamp'
    assert stamp in build_line(autofill + '.ninja', autofill + '.inputdeps.stamp')
    assert 'gen/third_party/libphonenumber/phonenumbers/phonenumber.pb.h' in build_line('toolchain.ninja', stamp)
    includes = next(line.split() for line in (out / (autofill + '.ninja')).read_text().splitlines()
                    if line.startswith('include_dirs ='))
    for arg in ['-I../tree', '-I../tree/third_party/libphonenumber/dist/cpp/src',
                '-Igen/third_party/libphonenumber', '-I../tree/third_party/abseil-cpp']:
        assert arg in includes
    assert (tree / phone).samefile(header)
    print('Ordered Autofill via', stamp, 'to phonenumbers/phonenumber.pb.h')
    print('Autofill include paths resolve the Chromium API, upstream library and protobuf output')

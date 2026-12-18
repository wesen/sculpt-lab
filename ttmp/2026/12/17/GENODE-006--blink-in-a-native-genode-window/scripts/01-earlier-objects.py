"""Diagnostic only. Link our client with one earlier compiler configuration.

Use matched flags throughout the Chromium side of the ABI. This object set
was cross-built from source with TOOLKIT_QT, so it can never certify the
independent GN graph. No Qt library or glue object is selected.
"""
from pathlib import Path
import shlex
import subprocess
import sys

root = Path.cwd()
cross = root / 'build/utils/usr/local/genode/tool/25.05/bin'
source = root / 'repos/gems/experiments/blink/renderer/document.cc'
b = root / ('depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/'
            'qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64')
work = root / 'build/blink-link'
work.mkdir(exist_ok=True)
controller = 'obj/third_party/blink/renderer/controller/libblink_controller.a'
obj = 'obj/third_party/blink/renderer/controller/controller/controller_jumbo_1.o'

def ninja(*args):
    return subprocess.check_output(['ninja', '-t', *args], cwd=b, text=True)

cmd = shlex.split(ninja('commands', '-s', obj))
assert cmd[0].endswith('genode-x86-g++') and '-DTOOLKIT_QT' in cmd
assert cmd[-2:] == ['-o', obj] and cmd[-4] == '-c'
flags = cmd[:cmd.index('-MMD')] + cmd[cmd.index('-MF')+2:-4]
assert obj not in flags
compiled = work / 'document.o'
if not compiled.exists() or compiled.stat().st_mtime < max(
        f.stat().st_mtime for f in [source, source.with_suffix('.h')]):
    print('Compiling diagnostic object with the matching legacy configuration', flush=True)
    subprocess.run(flags + ['-O1', '-g0', '-c', source, '-o', compiled],
                   cwd=b, check=True)
closure = set(ninja('inputs', controller).splitlines()) | {controller}
selected = [compiled]
for section in ['objects', 'archives']:
    entries = shlex.split((b / f'QtWebEngineCore_{section}.rsp').read_text())
    for file in map(Path, entries):
        if str(file.relative_to(b)) not in closure:
            continue
        if file.name in ('constructor_list.o', 'platform_list.o') and 'ozone' in file.parts:
            continue
        assert file.is_file() and 'QtWebEngineCore' not in file.parts
        selected.append(file)
print('Inputs', len(selected), flush=True)
rsp = work / 'objects.rsp'
inputs = ''.join(str(f)+'\n' for f in selected)
archive = work / 'experiment.a'
if (not archive.is_file() or not rsp.is_file() or rsp.read_text() != inputs
        or any(p.stat().st_mtime > archive.stat().st_mtime for p in selected)):
    rsp.write_text(inputs)
    new = work / 'temporary.a'
    if new.exists():
        new.unlink()
    subprocess.run([cross / 'genode-x86-ar', 'rcsT', new, '@'+str(rsp)], check=True)
    new.replace(archive)

# The old generated Ozone tables point at two Qt factories. This diagnostic
# uses Chromium's own headless pixmap factory and generated single-entry list.
ozone = root / 'build/native-v8/chromium/ui/ozone'
gen = work / 'ui/ozone'
gen.mkdir(parents=True, exist_ok=True)
subprocess.run([sys.executable, ozone / 'generate_ozone_platform_list.py',
                f'--output_cc={gen}/platform_list.cc', f'--output_h={gen}/platform_list.h',
                f'--output_txt={gen}/platform_list.txt', 'headless'], check=True)
subprocess.run([sys.executable, ozone / 'generate_constructor_list.py',
                f'--output_cc={gen}/constructor_list.cc', '--namespace=ui',
                '--typename=ClientNativePixmapFactory', '--platform=headless',
                '--using=gfx::ClientNativePixmapFactory',
                '--include="ui/gfx/client_native_pixmap_factory.h"'], check=True)
objects = []
for path in [gen / 'platform_list.cc', gen / 'constructor_list.cc',
             ozone / 'platform/headless/client_native_pixmap_factory_headless.cc']:
    out = work / (path.stem + '.o')
    subprocess.run([flags[0], '-I'+str(work), *flags[1:], '-O1', '-g0',
                    '-c', path, '-o', out], cwd=b, check=True)
    objects.append(out)
link = '-Wl,--no-whole-archive -Wl,-S ' + ' '.join(map(str, objects+[archive]))
subprocess.run(['make','-j1','-C',root / 'depot/lab/bin/x86_64/blink_window/local.build',
                'BLINK_ROOT='+str(root), 'DOCUMENT='+' '.join(map(str, objects+[archive])), 'BLINK='+str(work),
                'EXT_OBJECTS='+link,
                'CROSS_DEV_PREFIX='+str(cross / 'genode-x86-')], check=True)

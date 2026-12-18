"""Measure Dawn object membership with one GN dependency guard changed.

From the Genode source root use build/venv/bin/python3 -B. No compiler,
Ninja invocation, writes to a shared manifest, or changes to a source file.
"""
from collections import Counter
import difflib
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path.cwd().resolve()
blink = root / 'build/blink'
private = root / 'build/headless-lab'
dotfile = root / 'repos/gems/experiments/blink/gn/engine.gn'
gn = root / 'build/native-v8/gn/gn'
file = Path('services/on_device_model/BUILD.gn')
original = (root / 'build/native-v8/chromium' / file).read_text()
needle = '    if (is_linux || is_chromeos) {'
assert original.count(needle) == 1
replacement = """    # pre_sandbox_init.cc uses Dawn only for C++ IS_LINUX or IS_CHROMEOS.
    # This branch of Chromium also sets GN is_linux on BSD.
    if ((is_linux && !is_bsd) || is_chromeos) {"""
updated = original.replace(needle, replacement)
active = (blink / 'tree' / file).read_text()
assert active in (original, updated)
print(''.join(difflib.unified_diff(original.splitlines(True), updated.splitlines(True),
                                  'a/' + str(file), 'b/' + str(file), n=1)))

def members(folder, rule):
    line, = [s for s in (folder / rule).read_text().splitlines() if ': alink ' in s]
    return set(line.partition('|')[0].split()[3:])

with tempfile.TemporaryDirectory(dir=private) as work:
    dest = Path(work) / 'tree'
    source = blink / 'tree'
    for part in file.parts:
        dest.mkdir()
        for path in source.iterdir():
            if path.name != part:
                (dest / path.name).symlink_to(path)
        source = source / part
        dest = dest / part
    # Generate whichever of the two cases is absent from the live graph.
    dest.write_text(updated if active == original else original)
    assert not dest.samefile(source)
    assert source.read_text() == active
    print('Private override and original source are distinct inodes')
    out = Path(work) / 'out'
    live = blink / 'out'
    subprocess.run([gn, 'gen', out, '--threads=1', f'--root={Path(work)}/tree',
                    f'--dotfile={dotfile}', f'--script-executable={sys.executable}',
                    '--args=' + (live / 'args.gn').read_text()], check=True)
    baseline, guarded = (live, out) if active == original else (out, live)
    for rule in ['obj/third_party/blink/genode/document.ninja',
                 'obj/genode_browser/browser.ninja']:
        before = members(baseline, rule)
        after = members(guarded, rule)
        print(rule, 'before', len(before), 'after', len(after),
              'added', len(after - before), 'removed', len(before - after))
        print('Removed by subtree', Counter('/'.join(s.split('/')[1:5]) for s in before - after))
        print('Already built among removed', sum((live / path).is_file() for path in before - after))
        other = sorted(s for s in before - after if not s.startswith(
            ('obj/third_party/dawn/', 'obj/third_party/vulkan-deps/spirv-tools/')))
        print('Removed outside Dawn or SPIRV-Tools', other)
        assert not other and not (after - before)
        if rule.endswith('/document.ninja'):
            assert before == after
        else:
            assert before != after
    for rule in ['obj/services/on_device_model/on_device_model_service.ninja',
                 'obj/content/utility/utility.ninja', 'obj/content/browser/browser.ninja',
                 'obj/headless/headless_non_renderer.ninja', 'obj/genode_browser/browser.ninja']:
        def options(base):
            return [s for s in (base / rule).read_text().splitlines()
                    if s.startswith(('defines =', 'include_dirs =', 'cflags'))]
        same = options(live) == options(out)
        print(rule, 'compiler flags unchanged', same)
        if 'on_device_model' not in rule:
            assert same
        if not same:
            a = set(' '.join(options(baseline)).split())
            b = set(' '.join(options(guarded)).split())
            print('Options removed', sorted(a - b))
            print('Options added', sorted(b - a))
    assert source.read_text() == active

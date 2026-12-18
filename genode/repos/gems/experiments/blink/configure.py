"""Generate the Genode Chromium graph against an immutable prepared depot."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--browser', action='store_true', help='include the internet browser target')
options = parser.parse_args()
here = Path(__file__).resolve().parent
root = here.parents[3]
native = here.parent / 'native_html'
base = root / 'build/native-v8'
source = base / 'chromium'
build = root / 'build/blink'
tree = build / 'tree'
out = build / 'out'
subprocess.run([sys.executable, native / 'build-v8.py', '--prepare-only'],
               cwd=root, check=True)
node = shutil.which('node')
if not node:
    sys.exit('Node.js is required for Chromium generators')

# The Genode Chromium archive omits parts of WebUI's build tools. Reproduce
# the upstream production inputs without running npm package lifecycle code.
webui = build / 'webui'
webui.mkdir(parents=True, exist_ok=True)
npm = source / 'third_party/node'
stamp = webui / 'installed.lock'
if not (stamp.exists() and stamp.read_bytes() == (npm / 'package-lock.json').read_bytes()
        and (webui / 'node_modules/html-minifier/src/htmlminifier.js').exists()):
    for name in ['package.json', 'package-lock.json']:
        shutil.copyfile(npm / name, webui / name)
    subprocess.run(['npm', 'ci', '--ignore-scripts', '--no-bin-links', '--no-audit',
                    '--no-fund'], cwd=webui, check=True)
    for folder, key in [('node_modules/@types/d3', 'chromium_d3_types_index'),
                        ('node_modules/html-minifier', 'html_minifier'),
                        ('.', 'typescript'), ('.', 'lit_html')]:
        with (npm / 'patches' / (key + '.patch')).open('rb') as change:
            subprocess.run(['patch', '-p1', '--fuzz=0', '--batch'], cwd=webui / folder,
                           stdin=change, check=True)
    shutil.copyfile(webui / 'package-lock.json', stamp)

# TypeScript root checks and Node require() use the resolved script path.
# Place the small scripts themselves under the overlay so they see the same
# source root as GN. All third-party source files remain unmodified.
copies = {p.relative_to(source) for subdir in ['tools/typescript', 'tools/polymer',
                                               'third_party/node']
          for p in (source / subdir).iterdir() if p.suffix in ('.py', '.js', '.mjs')}

patches = {f.relative_to(here / 'patches').with_suffix(''): f
           for f in (here / 'patches').rglob('*.patch')}
links = {Path('third_party/node/node_modules'): webui / 'node_modules',
         Path('third_party/node/linux/node-linux-x64/bin/node'): Path(node).resolve(),
         Path('third_party/blink/genode'): here / 'renderer',
         Path('genode_pool'): here / 'pool'}
if options.browser:
    browser = runpy.run_path(str(here.parent / 'web_browser/prepare.py'))
    links.update(browser['browser_links'](source, root / 'build/headless-lab'))
private = set(patches) | set(links) | copies
dirs = {parent for path in private for parent in path.parents}
# Each parent must be a real directory before a child is written. Convert
# an old overlay link to a private directory when adding a new patch.
for rel in sorted(dirs):
    dest = tree / rel
    if dest.is_symlink():
        dest.unlink()
    dest.mkdir(parents=True, exist_ok=True)
    if not (source / rel).is_dir():
        continue
    for child in (source / rel).iterdir():
        name = rel / child.name
        if name not in dirs and name not in private and not (tree / name).is_symlink():
            (tree / name).symlink_to(child)
for rel in sorted(copies):
    dest = tree / rel
    if dest.is_symlink():
        dest.unlink()
    if not dest.exists() or dest.read_bytes() != (source / rel).read_bytes():
        shutil.copy2(source / rel, dest)
for path, target in links.items():
    dest = tree / path
    if dest.is_symlink() and dest.resolve() != target.resolve():
        dest.unlink()
    if not dest.is_symlink():
        dest.symlink_to(target)
    if dest.resolve() != target.resolve():
        sys.exit(f'Unexpected link for {dest}')
for path, patch in patches.items():
    original, dest = source / path, tree / path
    tmp = dest.with_name(dest.name + '.new')
    subprocess.run(['patch', '--batch', '--fuzz=0', '-o', tmp, original, patch],
                   check=True)
    if dest.is_symlink() or not dest.exists() or dest.read_bytes() != tmp.read_bytes():
        tmp.replace(dest)
    else:
        tmp.unlink()

v8 = (native / 'gn/args.gn').read_text().splitlines()
args = '\n'.join(s for s in v8 if not s.startswith(('v8_enable_lite_mode =', 'v8_monolithic =')))
args += f'\ngenode_root = "{root}"\n' + (here / 'gn/args.gn').read_text()
if options.browser:
    args += '\ngenode_browser = true\n'
subprocess.run([base / 'gn/gn', 'gen', out, f'--root={tree}',
                f'--dotfile={here}/gn/engine.gn', f'--script-executable={sys.executable}',
                f'--args={args}'], cwd=root, check=True)
rule = (out / 'obj/third_party/blink/renderer/controller/controller.ninja').read_text()
assert '-DTOOLKIT_QT' not in rule and 'QtWebEngineCore' not in rule

"""Compile selected Chromium source sets privately using the target GN rules."""
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ENGINE = ROOT / 'build/blink'
ACTIVE = ENGINE / 'out'
WORK = ROOT / 'build/transport/mojo'
OUT = WORK / 'out'
OVERLAY = WORK / 'overlay'


def write_changed(path, content):
    if not path.exists() or path.read_text() != content:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def overlay():
    # Apply exact source hunks to a private copy of each touched file.
    directory = HERE / 'patches'
    for patch in directory.rglob('*.patch'):
        name = patch.relative_to(directory).with_suffix('')
        src = ENGINE / 'tree' / name
        run = subprocess.run(['patch', '-s', '--batch', '--fuzz=0',
                              '-o', '-', src, patch],
                             check=True, capture_output=True, text=True)
        write_changed(OVERLAY / name, run.stdout)

    # Replace the POSIX mapper/region translation units with Genode's.
    for src in (ACTIVE / 'gen/base').glob('base_jumbo_*.cc'):
        lines = [line for line in src.read_text().splitlines()
                 if '/platform_shared_memory_mapper_posix.cc' not in line
                 and '/platform_shared_memory_region_posix.cc' not in line]
        for i, line in enumerate(lines):
            match = re.match(r'#include "\.\./tree/(.*)"', line)
            if match and (OVERLAY / match[1]).exists():
                lines[i] = f'#include "{OVERLAY / match[1]}"'
        write_changed(OVERLAY / 'gen/base' / src.name, '\n'.join(lines) + '\n')


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    overlay()
    # Only read the engine checkout and generated headers. No generated
    # targets or build metadata are ever written through these links.
    for link, src in ((WORK / 'tree', ENGINE / 'tree'), (OUT / 'gen', ACTIVE / 'gen')):
        if not link.is_symlink():
            link.symlink_to(src)
        if link.readlink() != src:
            raise ValueError(f'Unexpected Chromium link {link}')
    toolchain = (ACTIVE / 'toolchain.ninja').read_text()
    rule = re.search(r'^rule cxx\n(?:  .*\n)+', toolchain, re.MULTILINE).group()
    if '-D__GENODE__' not in rule or '-DTOOLKIT_QT' in rule:
        raise ValueError('Expected Genode Chromium compiler rule')
    native = rule.replace('rule cxx\n', 'rule genode\n')
    includes = ' '.join(f'-I{ROOT}/repos/{directory}' for directory in (
        'base/include/spec/x86_64', 'base/include/spec/x86',
        'base/include/spec/64bit', 'base/include',
        'os/include', 'libports/include'))
    native = native.replace(' -c ${in}',
                            ' -fexceptions -fvisibility=default ' + includes + ' -c ${in}')
    # Genode's RPC object pool uses dynamic_cast. Limit RTTI to the
    # entrypoint, as its Chromium Channel base class has RTTI disabled.
    entry = native.replace('rule genode\n', 'rule entry\n')
    entry = entry.replace(' -fexceptions ', ' -fexceptions -frtti ')
    rules = [rule, native, entry]
    objects = []
    targets = {
        'third_party/ipcz/src/impl_chromium': None,
        'third_party/ipcz/src/util_chromium': None,
        'third_party/ipcz/src/ipcz_chromium': None,
        'third_party/perfetto/src/tracing/client_api_without_backends': {
            'event_context', 'track_event_internal'},
        'mojo/public/c/system/system': None,
        'mojo/public/cpp/platform/platform': {
            'platform_handle', 'platform_channel', 'platform_channel_endpoint',
            'platform_channel_server_endpoint'},
        'mojo/public/cpp/system/system': {'invitation', 'buffer', 'message_pipe'},
        'mojo/core/impl_for_embedder': {
            'channel', 'configuration', 'connection_params', 'core_ipcz',
            'ipcz_api', 'platform_handle_in_transit', 'platform_handle_utils',
            'scoped_ipcz_handle'},
        'base/base': None,
    }
    for target, selected in targets.items():
        lines = (ACTIVE / 'obj' / (target + '.ninja')).read_text().splitlines()
        source_set = [line for line in lines if line.startswith((
            'defines = ', 'include_dirs = ', 'cflags = ', 'cflags_cc = '))]
        if len(source_set) != 4 or '-DTOOLKIT_QT' in source_set[0]:
            raise ValueError(f'Unexpected target flags for {target}')
        if not target.startswith('third_party/ipcz/'):
            source_set[1] = source_set[1].replace(
                'include_dirs = ', f'include_dirs = -I{OVERLAY} -I{HERE}/include -I. ')
        if target == 'mojo/core/impl_for_embedder':
            for name in ('platform/base/memory/platform_shared_memory_genode.cc',
                         'platform/mojo/core/channel_genode.cc',
                         'src/test/mojo_ipcz/main.cc'):
                output = f'obj/genode/{Path(name).stem}.o'
                compiler = 'entry' if name.endswith('/main.cc') else 'genode'
                source_set.append(f'build {output}: {compiler} {HERE / name}')
                objects.append(output)
        for line in lines:
            if not line.startswith('build obj/') or ': cxx ' not in line:
                continue
            # The original order-only stamp starts the full browser graph.
            # Headers and generated sources must already exist in ACTIVE.
            output, src = line[6:].split(': cxx ', 1)
            src = src.split()[0]
            if (selected and Path(src).stem not in selected
                    and '/ipcz_driver/' not in src):
                continue
            patched = OVERLAY / src.removeprefix('../tree/')
            if patched.exists():
                src = str(patched)
            if not (OUT / src).is_file():
                raise FileNotFoundError(src)
            objects.append(output)
            source_set.append(f'build {output}: cxx {src}')
        private = target.replace('/', '-') + '.ninja'
        (OUT / private).write_text('\n'.join(source_set) + '\n')
        rules.append(f'subninja {private}')
    rules.append('build transport_objects: phony ' + ' '.join(objects))
    (OUT / 'build.ninja').write_text('\n'.join(rules) + '\n')
    return [OUT / obj for obj in objects]


def archive(objects):
    # The link map identified these unmodified dependencies. A thin
    # archive leaves them in their original read-only locations. Keep the
    # private tracing objects separate from the shared browser's versions.
    for name in ('base/base_static', 'base/third_party/double_conversion',
                 'third_party/abseil-cpp/absl', 'third_party/boringssl/boringssl',
                 'third_party/boringssl/boringssl_asm',
                 'third_party/perfetto/src/base/base',
                 'third_party/perfetto/src/protozero/protozero'):
        files = sorted((ACTIVE / 'obj' / name).rglob('*.o'))
        if not files:
            raise FileNotFoundError(name)
        objects.extend(files)
    ar = ROOT / 'build/utils/usr/local/genode/tool/25.05/bin/genode-x86-ar'
    objects.remove(OUT / 'obj/genode/main.o')
    target = OUT / 'libmojo.a'
    manifest = target.with_suffix('.members')
    members = '\n'.join(f'{obj.stat().st_mtime_ns} {obj}' for obj in objects)
    if target.is_file() and manifest.is_file() and manifest.read_text() == members:
        return
    tmp = target.with_suffix('.new')
    if tmp.exists():
        tmp.unlink()
    subprocess.run([ar, 'rcsT', tmp, *objects], check=True)
    tmp.replace(target)
    manifest.write_text(members)
    print(f'Created {target} with {len(objects)} members')


if __name__ == '__main__':
    objects = generate()
    subprocess.run(['ninja', '-C', OUT, '-j1', '-k0', 'transport_objects'],
                   check=True)
    archive(objects)

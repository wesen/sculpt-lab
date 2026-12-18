"""Build the Genode Content process experiment using existing GN inputs."""
from pathlib import Path
import re
import shlex
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
WORK = ROOT / 'build/mojo-renderer'
EARLY = ROOT / 'build/headless-lab/early'
LEGACY = ROOT / ('depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/'
                 'qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64')
SOURCE = ROOT / 'depot/cproc/src/qt6_webengine/2026-10-27-a/src/lib/qt6_webengine/src/3rdparty/chromium'
TRANSPORT = HERE.parent / 'mojo_transport'
OVERLAY = WORK / 'overlay'
TOOL = ROOT / 'build/utils/usr/local/genode/tool/25.05/bin'


def write_changed(path, source):
    if not path.is_file() or path.read_text() != source:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)


def overlay():
    # Reuse the tested transport port, then apply Content-specific edits.
    patched = {}
    for folder in (TRANSPORT / 'patches', HERE / 'patches'):
        for patch in sorted(folder.rglob('*.patch')):
            name = patch.relative_to(folder).with_suffix('')
            if name not in patched:
                root = TRANSPORT if name.parts[0] in ('include', 'platform') else SOURCE
                patched[name] = (root / name).read_text()
            temporary = WORK / 'patch-input'
            temporary.write_text(patched[name])
            result = subprocess.run(
                ['patch', '-s', '--batch', '--fuzz=0', '-o', '-', temporary, patch],
                cwd=WORK, text=True, capture_output=True)
            if result.returncode:
                raise RuntimeError(f'{patch}: {result.stderr}')
            patched[name] = result.stdout
    for name, text in patched.items():
        write_changed(OVERLAY / name, text)


def includes():
    return ['-I' + str(p) for p in (OVERLAY, OVERLAY / 'include',
                                    HERE / 'include', TRANSPORT / 'include')]


def flags(target):
    rules = (LEGACY / 'toolchain.ninja').read_text()
    command = re.search(r'^rule cxx\n  command = (.*)$', rules, re.M)[1]
    ninja = (LEGACY / 'obj' / (target + '.ninja')).read_text()
    for key in ('defines', 'include_dirs', 'cflags', 'cflags_cc'):
        value = re.search('^' + key + ' = (.*)$', ninja, re.M)[1]
        command = command.replace('${' + key + '}', value)
    args = shlex.split(command)
    if args[1:4] != ['-MMD', '-MF', '${out}.d'] or args[-4:] != ['-c', '${in}', '-o', '${out}']:
        raise ValueError(f'Unexpected GN compiler recipe for {target}')
    if '-D__GENODE__' not in args or '-DTOOLKIT_QT' not in args:
        raise ValueError('The diagnostic must use the same ABI as its source objects')
    return [args[0]] + [
        '-I' + str((LEGACY / arg[2:]).resolve()) if arg.startswith('-I') else arg
        for arg in args[4:-4]] + ['-g0', '-O1']


def probe(extra, output):
    source = HERE / 'abi.cc'
    args = flags('mojo/core/impl_for_embedder')
    subprocess.run([args[0], *extra, *args[1:], '-c', source, '-o', output], check=True)
    symbols = subprocess.check_output([TOOL / 'genode-x86-nm', '-S', output], text=True)
    sizes = {s[3]: int(s[1], 16) for line in symbols.splitlines()
             if len(s := line.split()) == 4 and s[3].startswith('abi_')}
    print(output.name, sizes, flush=True)
    return sizes


def headless_flags():
    args = shlex.split((EARLY / 'headless.flags').read_text())
    assert args[1:3] == ['-MMD', '-MF'] and args[-4] == '-c'
    assert '-DTOOLKIT_QT' in args and '-D__GENODE__' in args
    ignored = {'-DHEADLESS_USE_PREFS', '-DHEADLESS_USE_POLICY', '-DHEADLESS_ENABLE_COMMANDS'}
    return [args[0], '-I' + str(EARLY / 'gen'), '-I' + str(EARLY / 'snapshot')] + [
        '-I' + str((LEGACY / arg[2:]).resolve()) if arg.startswith('-I') else arg
        for arg in args[4:-4] if arg not in ignored] + [
        '-I' + str(SOURCE / 'third_party/fontconfig/src'),
        '-I' + str(EARLY.parent / 'tree'), '-O1', '-g0']


def private_source(path):
    src = (LEGACY / path).resolve(strict=True)
    if '_jumbo_' in src.name:
        lines = []
        for line in src.read_text().splitlines():
            match = re.match(r'#include ".*?/chromium/(.+)"', line)
            if match:
                rel = Path(match[1])
                if rel.name in ('platform_shared_memory_mapper_posix.cc',
                                'platform_shared_memory_region_posix.cc'):
                    continue
                chosen = OVERLAY / rel
                if not chosen.is_file():
                    chosen = SOURCE / rel
                line = f'#include "{chosen}"'
            lines.append(line)
        write_changed(OVERLAY / path, '\n'.join(lines) + '\n')
        return OVERLAY / path
    rel = src.relative_to(SOURCE.resolve())
    return OVERLAY / rel if (OVERLAY / rel).is_file() else src


def build():
    # Only the OS-sensitive source sets and translation units are rebuilt.
    targets = {
        'mojo/public/cpp/platform/platform': {'platform_handle', 'platform_channel_endpoint'},
        'mojo/public/cpp/system/system': {'platform_handle', 'invitation'},
        'mojo/core/impl_for_embedder': {
            'channel', 'core_ipcz', 'platform_handle_in_transit',
            'platform_handle_utils', 'connection_params', 'broker_host',
            'broker_posix', 'core', 'data_pipe_consumer_dispatcher',
            'data_pipe_producer_dispatcher', 'shared_buffer_dispatcher'},
        'ipc/ipc': {'ipc_message_utils'},
        'base/base': {'base_jumbo_8', 'base_jumbo_9', 'base_jumbo_10',
                      'base_jumbo_11', 'base_jumbo_46'},
        'content/app/app': {'initialize_mojo_core'},
        'content/child/child': {'child_jumbo_1'},
        'content/renderer/renderer': {'renderer_jumbo_6'},
        'content/browser/browser': {'child_process_launcher_helper'},
    }
    graph = []
    objects = []

    def rule(name, args):
        command = shlex.join([args[0], *includes(), *args[1:]])
        graph.extend([f'rule {name}',
                      f'  command = {command} -MMD -MF $out.d -c $in -o $out',
                      '  description = CXX $out', '  depfile = $out.d',
                      '  deps = gcc'])

    for i, (target, selected) in enumerate(targets.items()):
        name = f'compile_{i}'
        rule(name, flags(target))
        compiled = set()
        path = LEGACY / 'obj' / (target + '.ninja')
        for line in path.read_text().splitlines():
            if not line.startswith('build obj/') or ': cxx ' not in line:
                continue
            output, src = line[6:].split(': cxx ', 1)
            src = src.split()[0]
            if Path(src).stem not in selected and '/ipcz_driver/' not in src:
                continue
            compiled.add(Path(src).stem)
            graph.append(f'build {output}: {name} {private_source(src)}')
            objects.append(output)
        if missing := selected - compiled:
            raise ValueError(f'Expected {missing} in {target}')

    native = flags('mojo/core/impl_for_embedder') + ['-fexceptions', '-fvisibility=default']
    native += ['-I' + str(ROOT / 'repos' / p) for p in (
        'base/include/spec/x86_64', 'base/include/spec/x86', 'base/include/spec/64bit',
        'base/include', 'os/include', 'libports/include')]
    rule('genode', native)
    for src in (HERE / 'channel_genode.cc',
                OVERLAY / 'platform/base/memory/platform_shared_memory_genode.cc'):
        output = f'obj/genode/{src.stem}.o'
        graph.append(f'build {output}: genode {src}')
        objects.append(output)
    rule('headless', headless_flags())
    graph.append(f'build obj/genode/content_main.o: headless {HERE / "content_main.cc"}')
    objects.append('obj/genode/content_main.o')
    rule('entry', native + ['-frtti'])
    graph.append(f'build obj/genode/main.o: entry {HERE / "main.cc"}')
    objects.append('obj/genode/main.o')
    graph.append('build renderer_objects: phony ' + ' '.join(objects))
    write_changed(WORK / 'build.ninja', '\n'.join(graph) + '\n')
    subprocess.run(['ninja', '-C', WORK, '-j1', '-k0', 'renderer_objects'], check=True)
    return objects


def response(objects):
    # GNU ld may extract the old jumbo object to satisfy any single reference
    # to a former OS primitive. Omit the entire replaced member in each
    # affected thin archive. All unchanged files stay in their original tree.
    unchanged = shlex.split((EARLY / 'browser.rsp').read_text())
    omit = {LEGACY / name for name in objects}
    omit.update(EARLY / 'obj/genode_browser' / name
                for name in ('browser.cc.o', 'toolbar.cc.o'))
    own = [WORK / name for name in objects if name != 'obj/genode/main.o']
    paths = [Path(p) for p in unchanged]
    archives = {LEGACY / f for f in (
        'obj/base/libbase.a', 'obj/content/child/libchild.a', 'obj/ipc/libipc.a',
        'obj/content/renderer/librenderer.a',
        'obj/mojo/public/cpp/platform/libmojo_cpp_platform.a',
        'obj/mojo/public/cpp/system/libmojo_public_system_cpp.a')}
    external = []
    replaced = set()
    ar = TOOL / 'genode-x86-ar'
    for p in paths:
        if p in omit:
            replaced.add(p)
            continue
        if p not in archives:
            external.append(p)
            continue
        thin = WORK / p.relative_to(LEGACY)
        members = [Path(x) for x in subprocess.check_output(
            [ar, 't', p], text=True).splitlines()]
        replaced.update(omit.intersection(members))
        keep = [m for m in members if m not in omit]
        assert keep and len(keep) < len(members)
        if not thin.exists() or thin.stat().st_mtime_ns < max(
                p.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns):
            thin.parent.mkdir(parents=True, exist_ok=True)
            tmp = thin.with_suffix('.new')
            tmp.unlink(missing_ok=True)
            subprocess.run([ar, 'crsT', tmp, *keep], check=True)
            tmp.replace(thin)
        external.append(thin)
    assert omit - replaced == {p for p in omit if p.parent == LEGACY / 'obj/genode'}
    assert not any(p.parent.name == 'genode_browser' for p in external)
    assert len(external) < len(paths)
    output = WORK / 'renderer.rsp'
    write_changed(output, ''.join(shlex.quote(str(p)) + '\n' for p in own + external))
    if any(p.stat().st_mtime_ns > output.stat().st_mtime_ns for p in own + external
           if p.is_relative_to(WORK)):
        output.touch()
    print('Private link inputs', len(own), 'unchanged', len(external), flush=True)


if __name__ == '__main__':
    WORK.mkdir(parents=True, exist_ok=True)
    overlay()
    if '--objects' in sys.argv:
        response(build())
    else:
        baseline = probe([], WORK / 'stock.o')
        candidate = probe(includes(), WORK / 'native.o')
        if candidate != baseline:
            raise RuntimeError('Content and native handle layouts differ')

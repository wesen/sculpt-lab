"""Read-only inventory of the pending browser archive and resource pack edges.

Use the existing Chromium GN manifest format at the pinned revision. Never invoke
Ninja in the real build directories. Its dependency reader uses a private copy
of the previous compiler's header observations. Timings are worker elapsed
seconds, and the matched path sample comes from another feature configuration.
"""
from collections import Counter, defaultdict
from functools import cache
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from time import strftime

out, old, private = (Path(v).resolve() for v in sys.argv[1:])
targets = ['obj/genode_browser/libbrowser.a', 'headless_lib_data.pak',
           'headless_lib_strings.pak']
print('Snapshot', strftime('%Y-%m-%d %H:%M:%S %Z'))
print('Targets', *targets)

def timings(folder):
    result = {}
    for line in (folder / '.ninja_log').read_text().splitlines():
        fields = line.split('\t')
        if len(fields) == 5 and fields[0].isdigit():
            result[fields[3]] = (int(fields[1])-int(fields[0])) / 1000
    return result

def group(name):
    return '/'.join(name.split('/')[1:3])

old_time = timings(old)
built = timings(out)
edges = {}
includes = {}
todo = ['build.ninja']
while todo:
    manifest = todo.pop()
    dirs = ()
    for line in (out / manifest).read_text().splitlines():
        if line.startswith('include_dirs ='):
            dirs = tuple(x.removeprefix('-I') for x in line.split()[2:] if x.startswith('-I'))
        if line.startswith('subninja '):
            todo.append(line.split()[1])
        if not line.startswith('build '):
            continue
        left, right = line.removeprefix('build ').split(': ', 1)
        outputs = [sys.intern(x) for x in left.split()]
        command, *args = right.split()
        if command in ('cc', 'cxx'):
            includes[outputs[0]] = dirs
        deps = [sys.intern(arg) for arg in args if arg not in ['|', '||']]
        edge = outputs, command, deps
        for name in outputs:
            edges[name] = edge

seen = set()
missing = set()
closure = set()
queue = targets.copy()
while queue:
    node = queue.pop()
    if node in seen:
        continue
    if node not in edges:
        if not (out / node).exists():
            missing.add(node)
        seen.add(node)
        continue
    outputs, command, deps = edges[node]
    seen.update(outputs)
    closure.add(outputs[0])
    queue.extend(deps)

objects = {n for n in closure if n.endswith('.o') and n.startswith('obj/')}
pending = {n for n in objects if not (out / n).is_file()}
declared = {n for n in seen if n.startswith('gen/') and n in edges}
generated = {n for n in declared if (out / n).is_file()}
print('Object members', len(objects), 'absent', len(pending), 'present', len(objects - pending))
print('Generated files', len(declared), 'absent', len(declared-generated))
print('Missing source inputs', len(missing))
for name in sorted(missing):
    print('MISSING SOURCE', name)
actions = [n for n in closure if edges[n][1] not in
           ('stamp', 'phony', 'cxx', 'cc', 'asm', 'alink') and not (out/n).is_file()]
print('Pending generator and other actions', len(actions))
print('Generator subtrees', Counter(group(n) for n in actions))
for target in targets:
    print('Present', target, (out/target).is_file())

groups = defaultdict(list)
for obj in objects:
    groups[group(obj)].append(obj)
by_time = []
paired = {n for n in objects - pending if old_time.get(n) and built.get(n)}
print('Overlapping time sample', len(paired), 'ratio of sum current / historical',
      round(sum(built[n] for n in paired)/sum(old_time[n] for n in paired), 3))
for kind, files in groups.items():
    todo = [n for n in files if n in pending]
    if not todo:
        continue
    earlier = [old_time[n] for n in todo if n in old_time]
    current = [built[n] for n in files if n in built and n not in pending]
    by_time.append((sum(earlier), kind, len(todo), len(earlier), len(current),
                    statistics.median(current) if current else None))
print('Pending by historical worker seconds, sorted by matched path cost')
print('Seconds | prefix | pending | matches | current complete | current median seconds')
for seconds, kind, count, sample, done, median in sorted(by_time, reverse=True):
    print(round(seconds), kind, count, sample, done, round(median, 2) if done else '-')
print('Historical worker seconds', round(sum(x[0] for x in by_time)),
      'matched', sum(x[3] for x in by_time), 'of', len(pending))
print('Longest matched objects in each group')
for seconds, kind, *_ in sorted(by_time, reverse=True):
    choices = [(old_time[n], n) for n in groups[kind] if n in pending and n in old_time]
    if choices:
        print('Longest', *max(choices))

def legacy_deps(names):
    # Only a temporary copy is passed to the official Ninja dependency reader.
    with tempfile.TemporaryDirectory(dir=private) as tmp:
        directory = Path(tmp)
        shutil.copyfile(old / '.ninja_deps', directory / '.ninja_deps')
        (directory / 'build.ninja').write_text('build target: phony\n')
        with subprocess.Popen(['ninja', '-t', 'deps', *sorted(names)], cwd=directory,
                              stdout=subprocess.PIPE) as child:
            for line in child.stdout:
                if line.startswith(b'obj/'):
                    obj = line.partition(b':')[0].decode()
                    assert obj in names
                if line.startswith(b'    gen/'):
                    yield obj, line.strip().decode()
            if child.wait():
                raise RuntimeError('Ninja dependency read failed')

coverage = set()
legacy_headers = defaultdict(set)
for obj, path in legacy_deps(pending & old_time.keys()):
    if path.endswith(('.h', '.inc', '.hpp')):
        coverage.add(obj)
        legacy_headers[path].add(obj)
print('Earlier compiler dependencies', len(coverage), 'pending objects with recorded generated includes')
print('Generated header paths in matched sample', len(legacy_headers))
for name in sorted(legacy_headers.keys() - declared):
    count = len(legacy_headers[name])
    if name in generated:
        continue
    print('OUTSIDE GENERATED CLOSURE', name, count, 'includes, e.g.', min(legacy_headers[name]))
print('Pending generated headers in matched sample', len((legacy_headers.keys() & declared) - generated))

def transitive_inputs(inputs):
    """Find a generated file through order-only and implicit dependencies."""
    pending_inputs = list(inputs)
    reached = set()
    while pending_inputs:
        item = pending_inputs.pop()
        if item not in edges or item in reached:
            continue
        products, command, deps = edges[item]
        reached.update(products)
        pending_inputs.extend(deps)
    return reached

@cache
def exists(path):
    return (out / path).is_file()

@cache
def resolve(name, dirs):
    for directory in dirs:
        path = os.path.normpath(directory + '/' + name)
        if path in edges or exists(path):
            return path

quoted_include = re.compile(rb'^[ \t]*#[ \t]*include[ \t]+"([^"]+)"', re.M)

@cache
def direct(source):
    if not exists(source):
        return set()
    return {m.group(1).decode() for m in quoted_include.finditer((out / source).read_bytes())}

@cache
def merge_sources(generated):
    if generated not in edges:
        return set()
    return {f for f in edges[generated][2] if f.startswith('../tree/')
            and f.endswith(('.cc', '.cpp', '.c'))}

units = defaultdict(set)
files = defaultdict(set)
unsupported = set()
for obj in sorted(pending):
    if obj not in includes:
        continue
    src, *deps = edges[obj][2]
    key = (includes[obj], tuple(deps))
    units[key].add(obj)
    if src.startswith('gen/') and '_jumbo_' in src:
        files[key].update(merge_sources(edges[src][0][0]))
    elif exists(src):
        files[key].add(src)
    else:
        unsupported.add(src)
print('Object input groups', len(units))
print('Unwritten sources without eager include data', len(unsupported))
known = defaultdict(set)
for path, nodes in legacy_headers.items():
    for node in nodes:
        known[node].add(path)
unchecked = defaultdict(set)
unordered = defaultdict(set)
outside = defaultdict(set)
direct_generated = set()

for key, objs in units.items():
    dirs, deps = key
    sources = files[key]
    if not sources:
        continue
    # For generated input files, a single generation action may also write
    # a required header. Include each source edge in the ordered closure.
    ordered = transitive_inputs(set(deps) | {edges[obj][2][0] for obj in objs})
    for obj in objs:
        for path in known[obj] - ordered:
            unordered[path].add(('legacy-observation', obj))
    for source in sorted(sources):
        stem = source.rsplit('.', 1)[0]
        for filename in [source, stem + '.h']:
            if not exists(filename):
                continue
            for name in sorted(direct(filename)):
                first = os.path.normpath(os.path.dirname(filename) + '/' + name)
                path = first if first in edges or exists(first) else resolve(name, dirs)
                if path is None:
                    unchecked[name].add(filename)
                elif path in edges and path.startswith('gen/'):
                    direct_generated.add(path)
                    if path not in declared:
                        outside[path].add(filename)
                    elif path not in ordered:
                        unordered[path].add(('direct', filename))
print('Source files and matching headers read', direct.cache_info().currsize)
print('Direct generated includes', len(direct_generated))
print('Unresolved quoted header paths', len(unchecked))
for name, sources in sorted(unchecked.items()):
    print('UNRESOLVED', name, len(sources), min(sources))
for name, sources in sorted(outside.items()):
    print('OUTSIDE', name, len(sources), min(sources))
for name, sources in sorted(unordered.items()):
    print('ORDER?', name, len(sources), min(sources), 'already exists', exists(name))
print('This reports all branches and compares stale observations. Check conditionals by hand.')

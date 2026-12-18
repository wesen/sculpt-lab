"""Increase only the managed limit in the staged, uncompressed Sculpt option."""
from pathlib import Path
from subprocess import run
import argparse
import mmap
import tempfile

args = argparse.ArgumentParser(description=__doc__)
args.add_argument('base', type=Path)
args.add_argument('output', type=Path)
args.add_argument('--clock', action='store_true')
a = args.parse_args()
here = Path(__file__).resolve().parent
old = (b'+ child depot_rom | binary: cached_fs_rom | ram: 416M | caps: 464 | version: 1\n'
       b'  + managed | max_ram: 2G | max_caps: 464\n')
new = old.replace(b'max_caps: 464', b'max_caps: 928')
# Permit up to one additional initial budget. No extra caps assigned at start.
with a.base.open('rb') as fd, mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ) as raw:
    offset = raw.find(old)
    if offset < 0 or raw.find(old,offset+1) >= 0:
        raise ValueError("expected exactly one budgeted depot_rom option")
if a.clock:
    run(['python3','-B',here/'clock-overlay.py',a.base,a.output],check=True)
else:
    with a.output.open('xb'):
        pass
    run(['qemu-img','create','-q','-f','qcow2','-F','raw','-b',a.base.resolve(),a.output],check=True)
with tempfile.TemporaryDirectory(dir=here.parent/'sources/local') as tmp:
    src, check = Path(tmp)/'option', Path(tmp)/'readback'
    src.write_bytes(new)
    run(['qemu-io','-f','qcow2','-c',f'write -q -s {src} {offset} {len(new)}',a.output],check=True)
    sector = 512
    first, inside = divmod(offset,sector)
    end = (offset + len(new) + sector - 1)//sector
    run(['qemu-img','dd','-f','qcow2',f'bs={sector}',f'skip={first}',f'count={end}',
         f'if={a.output}',f'of={check}'],check=True)
    if check.read_bytes()[inside:inside+len(new)] != new:
        raise ValueError("Sculpt option readback differs")
print('Verified depot_rom initial 464 max 928 at',offset)

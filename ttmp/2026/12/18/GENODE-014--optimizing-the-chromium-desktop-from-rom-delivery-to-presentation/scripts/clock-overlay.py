"""Make a disposable kernel-only overlay for the prepared ext2 Sculpt image."""
import argparse
import hashlib
import mmap
from pathlib import Path
from subprocess import run
import tempfile

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("image",type=Path)
ap.add_argument("output",type=Path)
args = ap.parse_args()
ticket = Path(__file__).resolve().parents[1]
old = next(ticket.parent.glob('GENODE-013--*/sources/local/core/bin/sel4-pc')).read_bytes()
new = (ticket/'sources/local/clock/bin/sel4-pc').read_bytes()
if len(old) != len(new) or old == new:
    raise ValueError("experiment requires distinct same-size kernel files")
# debugfs stat /boot/sel4 on the lab packer's ext2 volume shows 12 direct
# blocks, one indirect metadata block, then the remaining contiguous data.
block = 4096
split = 12 * block
with args.image.open('rb') as fd, mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ) as disk:
    at = disk.find(old[:split])
    if (at < 0 or at % block or disk.find(old[:split], at+1) >= 0 or
        disk[at+split+block:at+len(old)+block] != old[split:]):
        raise ValueError("base kernel location or contents differ from the lab layout")
with args.output.open('xb'):
    pass
run(['qemu-img','create','-q','-f','qcow2','-F','raw','-b',args.image.resolve(),args.output],check=True)
with tempfile.TemporaryDirectory(dir=ticket/'sources/local') as tmp:
    src = Path(tmp)/'kernel'
    check = Path(tmp)/'verify'
    for offset,part in [(at,new[:split]), (at+split+block,new[split:])]:
        src.write_bytes(part)
        run(['qemu-io','-f','qcow2','-c',f'write -q -s {src} {offset} {len(part)}',args.output],check=True)
        run(['qemu-img','dd','-f','qcow2',f'bs={block}',f'skip={offset//block}',
             f'count={(offset+len(part)+block-1)//block}',f'if={args.output}',f'of={check}'],check=True)
        if check.read_bytes()[:len(part)] != part:
            raise ValueError("kernel readback differs")
        print("Verified",offset,len(part))
print('old',hashlib.sha256(old).hexdigest(),'new',hashlib.sha256(new).hexdigest())

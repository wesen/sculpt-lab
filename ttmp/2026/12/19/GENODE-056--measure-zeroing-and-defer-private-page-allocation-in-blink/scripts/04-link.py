#!/usr/bin/env python3
"""Remove six complete FFmpeg NOBITS sections from the writable load."""
from pathlib import Path
import subprocess, sys

work = Path(__file__).resolve().parents[1]/'sources/local'
seed = next(work.parents[2].glob('GENODE-055--*/sources/local'))
# Keep references within the PC small code model. Genode's test/rm_fault
# uses this PC address beyond the 350 MiB linker area and below stacks.
addr = 0x18000000
names = ['.lbss.ff_tx_tab_%d_float' % (1<<n) for n in range(21,15,-1)]
def elf(binary, mode):
    return subprocess.check_output(['readelf',mode,binary],text=True).splitlines()
def section(binary, name):
    line, = (line for line in elf(binary,'-SW') if '] '+name+' ' in line)
    _, kind, start, _, size, *_ = line.split(']')[1].split()
    assert kind=='NOBITS'
    return int(start,16),int(size,16)
def loads(binary):
    return [(int(x[2],16),int(x[4],16),int(x[5],16)) for line in elf(binary,'-lW')
            if (x:=line.split()) and x[0]=='LOAD']
old = seed/'native55.blink_window'
sizes = [section(old,n)[1] for n in names]
assert sizes==[(1<<n)+4 for n in range(21,15,-1)]
size = (sum((n+31)//32*32 for n in sizes)+4095)//4096*4096
if len(sys.argv)==1:
    ld = (seed/'split.ld').read_text()
    key = '  _prog_img_end = .;'
    assert ld.count(key)==1
    table = f"""
  .ff_tables {addr:#x} (NOLOAD) :
  {{
    __tables_start = .;
    *({' '.join(names)})
    . = ALIGN(4096);
    __tables_end = .;
  }} :NONE
  ASSERT(SIZEOF(.ff_tables) == {size}, "unexpected table size")
"""
    (work/'tables.ld').write_text(ld.replace(key,key+table))
else:
    binary = Path(sys.argv[1])
    assert section(binary,'.ff_tables')==(addr,size)
    rx, rw = loads(binary)
    assert all(start+length<=addr or start>=addr+size for start,_,length in (rx,rw))
    print("ELF56",binary.name, "loads", rx, rw, "tables",addr,size)
    print("RW bytes including rounding, original and candidate",
          *((n+4095)//4096*4096 for n in (loads(old)[1][2],rw[2])))

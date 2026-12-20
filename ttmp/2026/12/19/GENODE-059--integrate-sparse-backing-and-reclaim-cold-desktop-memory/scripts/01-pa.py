#!/usr/bin/env python3
"""Run from build/blink/out. Substitute one owner-aware object in the 055 archive."""
from pathlib import Path
import shlex, subprocess, sys
here=Path(__file__).resolve().parent
out=here.parent/'sources/local'
pressure=sys.argv[1:]==['pressure']
gin=sys.argv[1:]==['gin']
prefix='base/allocator/partition_allocator/src/partition_alloc/'
target='obj/'+prefix+'allocator_core/page_allocator.o'
src='../tree/'+prefix+'page_allocator.cc'
if gin:
    target='obj/gin/gin/v8_platform_page_allocator.o'
    src='../tree/gin/v8_platform_page_allocator.cc'
header=Path('partition_alloc/page_allocator_internals_posix.h')
if gin:header=Path('gin/v8_platform_page_allocator.cc')
if pressure:
    target="obj/third_party/blink/genode/document/document.o"
    src="../tree/third_party/blink/genode/document.cc"
else:
    (out/header.parent).mkdir(exist_ok=True)
    (out/header).write_bytes((Path(src) if gin else Path('../tree')/prefix/header.name).read_bytes())
    subprocess.run(['patch','-p1','-i',str(here/('gin.patch' if gin else 'owner.patch'))],cwd=out,check=True)
line=subprocess.check_output(['ninja','-t','commands',target],text=True).splitlines()[-1]
args=shlex.split(line)
assert args[-4:]==['-c',src,'-o',target]
obj=out/Path(target).name
names={target:str(obj),target+'.d':str(obj)+'.d'}
if gin:names[src]=str(out/header)
extra=['-I',str(out),'-iquote',str(Path(src).parent)]
if pressure:
    repo=Path('../../../repos/gems/experiments').resolve()
    names[src]=str(repo/'blink/renderer/document.cc')
    extra=['-DFLEET_HEAP','-DFLEET_PRESSURE','-iquote',str(repo/'services/include')]
subprocess.run([args[0]]+extra+[names.get(x,x) for x in args[1:]],check=True)
assert (' T blink_low_memory' if pressure else ' U genode_v8_data' if gin else ' U genode_data_pages') in subprocess.check_output(['nm',str(obj)],text=True)
members=next(here.parents[1].glob('GENODE-055--*/sources/local/members')).read_text().splitlines()
orig=str(Path(target).resolve())
if pressure:orig=str(next(here.parents[1].glob('GENODE-055--*/sources/local/document.o')))
assert members.count(orig)==1
members[members.index(orig)]=str(obj)
(out/'members').write_text('\n'.join(members)+'\n')
subprocess.run(['ar','crsT',str(out/('pressure.a' if pressure else 'gin.a' if gin else 'libdocument.a')),'@'+str(out/'members')],check=True)

"""Instrument GENODE-014's transfer probe in a private cached_fs_rom copy."""
import subprocess
import sys
from pathlib import Path
here = Path(__file__).resolve().parent
original = Path("repos/os/src/server/cached_fs_rom/main.cc")
dest = Path(sys.argv[1])
old = next(here.parents[2].glob('GENODE-014--*/scripts/instrument.py'))
subprocess.run([sys.executable,'-B',old,original,dest],check=True)
s = dest.read_text()
def sub(a,b):
    global s
    if s.count(a)!=1: raise ValueError(a)
    s = s.replace(a,b)
sub('struct Cached_fs_rom::Cached_rom final', '''
static inline unsigned long ticks()
{
    unsigned lo, hi;
    asm volatile("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return ((unsigned long)hi << 32) | lo;
}
struct Cached_fs_rom::Cached_rom final''')
sub('File_system::Packet_descriptor _raw_pkt', '''
        unsigned long started=ticks(), submitted=0, ack_ticks=0, copy_ticks=0, sync_ticks=0;
        File_system::Packet_descriptor _raw_pkt''')
sub('Transfer_space::Element        _transfer_elem;', '''
        unsigned long allocated=ticks();
        Transfer_space::Element        _transfer_elem;''')
sub('_fs.tx()->submit_packet(packet);', 'submitted=ticks(); _fs.tx()->submit_packet(packet);')
sub('auto const pkt_seek = packet.position();', 'ack_ticks += ticks()-submitted; auto const pkt_seek = packet.position();')
sub('memcpy(dst, _fs.tx()->packet_content(packet), n);','''auto t=ticks();
                memcpy(dst, _fs.tx()->packet_content(packet), n);
                auto m=ticks(); copy_ticks+=m-t;''')
sub('cache_coherent((addr_t)dst, n);','cache_coherent((addr_t)dst, n); sync_ticks += ticks()-m;')
sub('_cached_rom.seal();','''auto const t=ticks();
                _cached_rom.seal();
                auto const stop=ticks();
                if (measured)
                    log("PERF fill=",trace_id," name=",path()," alloc=",allocated-started,
                        " ack=",ack_ticks," copy=",copy_ticks," sync=",sync_ticks,
                        " seal=",stop-t," total=",stop-started);''')
sub('if (rom->sealed()) {','''if (rom->sealed()) {
            if (rom->file_size > fs.tx()->bulk_buffer_size()/2)
                log("PERF sealed=", path, " bytes=",rom->file_size);''')
sub('rom = new (heap) Cached_rom(env, cache, path, size_t(file_size));','''auto const reserve_start=ticks();
            rom = new (heap) Cached_rom(env, cache, path, size_t(file_size));
            auto const reserved=ticks();
            if (file_size > fs.tx()->bulk_buffer_size()/2)
                log("PERF reserve=",path," ticks=",reserved-reserve_start," bytes=",file_size);''')
if sys.argv[2]=='half':
    sub('_fs.tx()->bulk_buffer_size()/2','_fs.tx()->bulk_buffer_size()/4')
dest.write_text(s)

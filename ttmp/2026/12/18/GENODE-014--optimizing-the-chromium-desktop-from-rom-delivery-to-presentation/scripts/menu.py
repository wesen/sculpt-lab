"""Time the appearance of the Sculpt menu on a fresh lab boot."""
import argparse
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from PIL import Image

ticket = Path(__file__).resolve().parents[1]
scripts = next(ticket.parents[1].glob("17/GENODE-010--*/scripts"))
sys.path.insert(0,str(scripts/'10-serial'))
spec = importlib.util.spec_from_file_location('recorder',scripts/'10-serial/profile.py')
rec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rec)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('name')
parser.add_argument('image')
parser.add_argument('ram')
parser.add_argument('--cpus', default='2')
parser.add_argument('--recipe', choices=['lab', 'upstream'], default='lab')
parser.add_argument('--sample-from-launch', action='store_true')
parser.add_argument('--entry', help='ELF entry address in hex for the lab launcher')
args = parser.parse_args()
name, image, ram = args.name, args.image, args.ram
directory = ticket/'sources'
shot = directory/'local'/(name+'.ppm')
sock = Path('..')/(name+'.qmp')
# Interior pixels of Files and Components vary with Sculpt's display scale.
menus = {}
for size, region, filename in [
    ((1920,1080), (874,10,1046,29), 'menu-reference.png'),
    ((1024,768), (446,11,577,28), 'menu-1024.png'),
]:
    if size == (1024,768) and Path(image).name == 'sculpt-21-10.img':
        filename = 'menu-21.png'
    with Image.open(directory/'screenshots'/filename) as ref:
        menus[size] = (region, ref.crop(region).convert('RGB').tobytes())
marks = {}
go = threading.Event()
def elapsed():
    return round(time.monotonic()-start,6)

def serial():
    with (directory/'local'/(name+'.serial')).open('wb') as log:
        for line in guest.stdout:
            now = elapsed()
            log.write(line)
            for key, token in [('kernel',b'Boot config: debug_port'),('nova',b'NOVA Microhypervisor'),('user',b'dropped to user space'),
                               ('init',b'assigned to init'),('fb',b'using boot framebuffer:'),
                               ('retype_start',b'PERF span=retype phase=begin bits=12'),
                               ('retype_end',b'PERF span=retype phase=end bits=12'),
                               ('folio',b'blink Blink first frame'),('browser',b'web_browser content frame')]:
                if token in line:
                    marks.setdefault(key, now)
            if 'fb' in marks:
                go.set()
    go.set()

if sock.exists() or (directory/'screenshots'/(name+'.png')).exists():
    raise ValueError('choose a fresh capture name')
command = ['bash',scripts/'03-boot.sh',image,name,'',args.cpus,ram,'memfd',sock,'none']
if args.recipe == 'upstream':
    # Genode's KVM variant with disposable writes and off-screen video.
    command = ['qemu-system-x86_64', '-machine','q35','-accel','kvm','-cpu','host',
               '-smp',args.cpus,'-m',ram,'-drive',f'format=raw,file={image},snapshot=on',
               '-netdev','user,id=net0','-device','e1000,netdev=net0',
               '-serial','stdio','-display','none','-qmp',f'unix:{sock},server=on,wait=off']
if args.entry:
    if args.recipe != 'lab' or not args.sample_from_launch:
        parser.error('--entry requires the lab recipe and --sample-from-launch')
    entry = int(args.entry, 16)
    private = tempfile.TemporaryDirectory(dir='..')
    stub = Path(private.name) / 'gdb'
    command.append(stub)
pressure = rec.pressure()
start=time.monotonic()
with subprocess.Popen(command, stdin=subprocess.DEVNULL,
                      stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as guest:
    reader = threading.Thread(target=serial)
    reader.start()
    timer=threading.Timer(300,guest.kill)
    timer.start()
    try:
        if not args.sample_from_launch:
            go.wait()
        while not sock.exists() and guest.poll() is None:
            time.sleep(.01)
        with socket.socket(socket.AF_UNIX) as conn:
            conn.connect(str(sock))
            stream=conn.makefile('rwb',buffering=0)
            assert 'QMP' in json.loads(stream.readline())
            rec.qmp(stream,'qmp_capabilities')
            if args.entry:
                # Bracket resume at the first bootstrap instruction. QEMU starts
                # paused. Remove the hardware breakpoint and detach before sampling.
                lines = ['set pagination off', f'target remote {stub}', f'hbreak *{entry:#x}',
                         'continue', 'python import time',
                         'python print("ENTRY", int(gdb.parse_and_eval("$pc")), time.monotonic())',
                         'detach', 'python print("DETACHED", time.monotonic())']
                result = subprocess.run(['gdb','-nx','-batch'] +
                    [x for line in lines for x in ('-ex',line)], text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
                (directory/'local'/(name+'.gdb')).write_text(result.stdout)
                result.check_returncode()
                events = {line.split()[0]:line.split()[1:] for line in result.stdout.splitlines()
                          if line.startswith(('ENTRY ', 'DETACHED '))}
                pc, before_detach = events['ENTRY']
                if int(pc) != entry:
                    raise ValueError('wrong bootstrap address')
                marks['entry_pc'] = hex(entry)
                marks['detach_start'] = round(float(before_detach)-start,6)
                marks['detach_end'] = round(float(events['DETACHED'][0])-start,6)
            # 0.2 s sampling target resolves tenths of seconds. Report observed bounds.
            previous=0
            while guest.poll() is None:
                before=elapsed()
                rec.qmp(stream,'screendump',filename=str(shot))
                after=elapsed()
                with Image.open(shot) as im:
                    if im.size in menus:
                        region, menu = menus[im.size]
                    if im.size in menus and im.crop(region).convert('RGB').tobytes()==menu:
                        marks['size']=im.size
                        marks['host_wait_s']=round(rec.host(guest.pid)[3],6)
                        end=rec.pressure()
                        marks['cpu_pressure_s']=(end[0]-pressure[0])/1e6
                        if pressure[3] is not None and end[3] is not None:
                            marks['backup_cpu_s']=(end[3]-pressure[3])/1e6
                        marks['last_negative_start']=previous
                        marks['menu_by']=after
                        im.save(directory/'screenshots'/(name+'.png'))
                        break
                if 'folio' in marks and 'browser' in marks:
                    break
                previous=before
                time.sleep(.2)
    finally:
        timer.cancel()
        guest.terminate()
        reader.join()
if args.entry:
    private.cleanup()
print(json.dumps(dict(name=name,image=image,ram_mib=int(ram),cpus=int(args.cpus),
                      recipe=args.recipe,from_launch=args.sample_from_launch,**marks)))
if 'menu_by' not in marks:
    raise SystemExit("menu not matched")
shot.unlink()

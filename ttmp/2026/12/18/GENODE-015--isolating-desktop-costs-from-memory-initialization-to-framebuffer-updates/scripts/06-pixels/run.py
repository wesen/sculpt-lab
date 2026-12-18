#!/usr/bin/env python3
"""Run in tmux under flock /tmp/genode15-qemu.lock. Pass private scratch directory and fresh run name."""
import csv
import hashlib
import http.server
import importlib.util
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from PIL import Image,ImageChops

S=Path(__file__).resolve().parent
H=S.parents[1]
M=next(H.parents[1].glob('17/GENODE-010--*/scripts'))
B=next(H.parents[1].glob('17/GENODE-006--*/scripts'))
sys.path.insert(0,str(M/'10-serial'))
spec=importlib.util.spec_from_file_location('recorder',M/'10-serial/profile.py')
rec=importlib.util.module_from_spec(spec)
spec.loader.exec_module(rec)
ram=Path(sys.argv[1]).resolve()
name=sys.argv[2]
socket_path=ram/(name+'.qmp')
assert name.isalnum() and ram.is_relative_to('/dev/shm')
assert not (Path('..')/(name+'.sock')).exists()
# Optional comparison runs use a supplied desktop image without the PXL probe.
comparison=len(sys.argv)>3
image=Path(sys.argv[3]).resolve() if comparison else ram/'pixels.img'
mode=sys.argv[4] if comparison else 'probe'
work=Path(sys.argv[5])/name if comparison else H/'sources/local/pixels'/name
work.mkdir()
log=work/'serial.log'
page=(S/'fixture.html').read_bytes()
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(page)))
        self.end_headers()
        self.wfile.write(page)

def monitor(*actions):
    subprocess.run([sys.executable,'-B',B/'04-monitor.py',name,*actions],check=True)

def screen():
    target=ram/'guest.ppm'
    rec.qmp(stream,'screendump',filename=str(target))
    t=time.monotonic()
    with Image.open(target) as im:
        return t,im.convert('RGB')

def await_line(text,start=0):
    # Same limit as the GENODE-010 recorder.
    end=time.monotonic()+300
    while guest.poll() is None and time.monotonic()<end:
        if b'illegal WRITE' in log.read_bytes()[start:]:
            raise RuntimeError('Guest mapping fault')
        if text in log.read_bytes()[start:]:
            return
        time.sleep(.1)
    raise RuntimeError(text)

def key(k):
    rec.qmp(stream,'human-monitor-command',**{'command-line':'sendkey '+k+' 20'})

def event(k,mode):
    # Coordinates of the 1024x932 page in the default dual-window layout.
    rect=(30,141,1054,1073) if mode=='atlas' else (32,114,1056,1046)
    _,prior=screen()
    old=prior.crop(rect)
    index=log.stat().st_size
    cpu0=sum(rec.host(guest.pid)[:3])
    start=time.monotonic()
    key(k)
    neg=0
    while True:
        before=time.monotonic()-start
        at,im=screen()
        bounds=ImageChops.difference(old,im.crop(rect)).getbbox()
        if bounds:
            break
        if before>10 or b'illegal WRITE' in log.read_bytes()[index:]:
            im.save(work/'no-change.png')
            raise RuntimeError(('No visible change',k,mode))
        neg=before
    cpu1=sum(rec.host(guest.pid)[:3])
    # One second for input and compositor queues to drain, outside the measured window.
    time.sleep(1)
    _,last=screen()
    visible=last.crop(rect)
    bounds=ImageChops.difference(old,visible).getbbox()
    last.save(work/f'{mode}-{k}.png')
    digest=hashlib.sha256(visible.tobytes()).hexdigest()
    offsets=log.read_bytes()[index:].splitlines()
    ids=[line.split(b'PXL ')[1].split()[0].decode() for line in offsets if b'PXL ' in line and b' live ' in line]
    item=(mode,k,round(neg*1000,3),round((at-start)*1000,3),round((cpu1-cpu0)*1000,3),bounds,digest,' '.join(ids))
    print(item,flush=True)
    writer.writerow(item)
    out.flush()

with http.server.HTTPServer(('127.0.0.1',0),Page) as server, \
     log.open('wb') as output, (work/'events.csv').open('w',newline='') as out:
    writer=csv.writer(out)
    writer.writerow(('pass','key','last_negative_ms','first_change_by_ms','qemu_cpu_ms','changed_bbox','rgb_sha256','serial_ids'))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    boot=time.monotonic()
    guest=subprocess.Popen(['bash',M/'03-boot.sh',image,name,'','2','8192','memfd',socket_path,'none'],
                           stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT)
    try:
        await_line(b'web_browser content frame')
        await_line(b'blink Blink first frame')
        if comparison:
            if mode=='atlas':
                await_line(b'DESK mounted web')
                await_line(b'DESK mounted folio')
            print('ready_observed_s',round(time.monotonic()-boot,3),'cpu_s',round(sum(rec.host(guest.pid)[:3]),3),flush=True)
        with socket.socket(socket.AF_UNIX) as conn:
            conn.connect(str(socket_path))
            stream=conn.makefile('rwb',buffering=0)
            assert 'QMP' in json.loads(stream.readline())
            rec.qmp(stream,'qmp_capabilities')
            # Start from a known corner and keep each PS/2 report in range.
            move = ['mouse_move -400 -435'] if not comparison else (
                ['mouse_move -110 -110','wait:0.06']*14 + ['mouse_move 100 65','wait:0.1']*3)
            nav_start=log.stat().st_size
            monitor('sendkey f12','wait:1',*move,'wait:1','mouse_button 1','wait:0.25',
                    'mouse_button 0','wait:1','sendkey ctrl-l','wait:1',f'text:http://10.0.2.2:{server.server_port}/',
                    'wait:1','sendkey ret')
            if comparison:
                await_line(b'probe nav=1 event=finish',nav_start)
            await_line(b'committed=1 error=0 net=0 http=200',nav_start)
            time.sleep(1)
            if comparison:
                monitor('mouse_button 1','wait:0.25','mouse_button 0','wait:1',
                        *(['mouse_move 0 -100','wait:0.1']*3),'wait:1')
            else:
                monitor('mouse_move 0 245','wait:1','mouse_button 1','wait:0.25','mouse_button 0','wait:1',
                        'mouse_move 0 -270','wait:1')
            screen()[1].save(work/'ready.png')
            if comparison:
                for k in '12345':
                    event(k,mode)
                print('COMPLETE')
                sys.exit(0)
            # Reverse the order for a second pair to expose order effects.
            for label,fkey in [('full1','f9'),('rows1','f10'),('rows2','f10'),('full2','f9')]:
                start=log.stat().st_size
                key(fkey)
                await_line(b'PXL mode',start)
                key('r')
                time.sleep(1)
                key('5')
                time.sleep(1)
                for k in 'r12345':
                    event(k,label)
                start=log.stat().st_size
                key('f7')
                await_line(b'PXL replay done',start)
                print(label,'replay done',flush=True)
    finally:
        guest.terminate()
        guest.wait()
        server.shutdown()
print('COMPLETE')

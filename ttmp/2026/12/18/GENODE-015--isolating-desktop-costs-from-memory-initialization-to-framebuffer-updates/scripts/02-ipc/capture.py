"""Run a single kernel control under the existing desktop launcher and QMP recorder."""
import argparse
from pathlib import Path
import importlib.util
import json
import socket
import subprocess
import sys
import threading
import time

here = Path(__file__).resolve().parent
ticket = here.parents[1]
scripts = next(ticket.parents[1].glob('17/GENODE-010--*/scripts'))
sys.path.insert(0,str(scripts/'10-serial'))
spec = importlib.util.spec_from_file_location('ipc_recorder',scripts/'10-serial/profile.py')
rec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rec)

def counters(stream):
    stats = rec.qmp(stream, 'query-stats', target='vcpu',
                    providers=[{'provider':'kvm','names':['exits']}])
    return {row['qom-path']: next(s['value'] for s in row['stats'] if s['name']=='exits')
            for row in stats}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('name')
parser.add_argument('image')
a = parser.parse_args()
sock = Path('..')/(a.name+'.qmp')
path = ticket/'sources/local/ipc'/(a.name+'.log')
path.parent.mkdir(parents=True,exist_ok=True)
args = ['bash',scripts/'03-boot.sh',a.image,a.name,'','2','8192','memfd',sock,'none']
with path.open('xb') as out, subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT) as vm:
    # Same watchdog as the GENODE-010 recorder.
    timer = threading.Timer(300, vm.kill)
    timer.start()
    start = end = None
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            while not sock.exists() and vm.poll() is None:
                time.sleep(.01)
            conn.connect(str(sock))
            stream = conn.makefile('rwb',buffering=0)
            assert 'QMP' in json.loads(stream.readline())
            rec.qmp(stream, 'qmp_capabilities')
            for line in vm.stdout:
                out.write(line)
                if b'IPC15 ERROR' in line:
                    raise RuntimeError(line)
                if b'IPC15 MEASURE' in line:
                    start = counters(stream)
                if b'IPC15 completed=' in line:
                    end = counters(stream)
                if b'IPC15 DONE' in line:
                    break
            else:
                raise RuntimeError('guest stopped before final IPC marker')
        assert start and end and len(start)==len(end)==2
        result = {cpu:end[cpu]-count for cpu,count in start.items()}
        out.write(('EXITS '+json.dumps(result)+'\n').encode())
        print(a.name, result, flush=True)
    finally:
        timer.cancel()
        vm.terminate()

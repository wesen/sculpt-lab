"""Run via flock /tmp/genode15-qemu.lock, one guest at a time."""
import subprocess, sys, threading
from pathlib import Path
ticket = Path(__file__).resolve().parents[2]
boot = next(ticket.parents[1].glob('17/GENODE-010--*/scripts/03-boot.sh'))
work = Path('/dev/shm/genode15-rpc')
kernel, tag = sys.argv[1:3]
image = work / kernel / 'var/run/rpc15.img'
log = ticket / 'sources/local/rpc' / (tag + '.serial')
end = sys.argv[3] if len(sys.argv) == 4 else 'RPC15 done'
(work / 'guest').mkdir(exist_ok=True)
with log.open('xb') as out, subprocess.Popen([
    'bash', boot, image, tag, '', '2', '8192', 'memfd'], cwd=work/'guest',
    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as vm:
    timer = threading.Timer(300, vm.kill)
    timer.start()
    try:
        # Use the desktop recorder's stuck-guest timeout.
        while vm.poll() is None:
            line = vm.stdout.readline()
            if not line:
                raise SystemExit('Missing completion')
            out.write(line)
            out.flush()
            if end.encode() in line:
                print('PASS', tag)
                break
            if b'RPC15 FAIL' in line:
                raise SystemExit('RPC15 client failed')
        else:
            raise SystemExit('Missing completion')
    finally:
        timer.cancel()
        vm.terminate()

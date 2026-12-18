"""Run under flock /tmp/genode15-qemu.lock with a fresh run name."""
from pathlib import Path
import subprocess
import sys
import threading

ticket = Path(__file__).resolve().parents[2]
boot = next(ticket.parents[1].glob('17/GENODE-010--*/scripts/03-boot.sh'))
work = Path('/dev/shm/genode19-hw')
tag = sys.argv[1]
log = ticket / 'sources/local' / (tag + '.serial')
(work / 'guest').mkdir(exist_ok=True)
required = {b'MOUNT19 removed', b'MOUNT19 PASS'}
with log.open('xb') as out, subprocess.Popen([
    'bash', boot, work / 'var/run/mount19.img', tag, '', '2', '8192', 'memfd'],
    cwd=work/'guest', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT) as vm:
    timer = threading.Timer(300, vm.kill)  # GENODE-015 recorder timeout
    timer.start()
    try:
        for line in vm.stdout:
            out.write(line)
            out.flush()
            if b'MOUNT19 FAIL' in line or b'Error:' in line:
                raise SystemExit(line.decode())
            required = {key for key in required if key not in line}
            if not required:
                break
        else:
            raise SystemExit(f'Missing {required}')
    finally:
        timer.cancel()
        vm.terminate()
print('PASS', tag)

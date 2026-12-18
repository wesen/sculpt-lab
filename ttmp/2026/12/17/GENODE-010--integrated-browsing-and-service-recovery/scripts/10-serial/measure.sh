#!/bin/bash
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
t=$(realpath "$here/../..")
f=$t/sources
mkdir -p "$f/local/serial"
umask 077
set -eu
name=$1
image=$2
cpus=${3:-2}
timeout --kill-after=10s 300s python3 -u - "$t/scripts/03-boot.sh" "$image" "$name" "$f/local/serial" "$cpus" <<'PY'
import sys,subprocess,time,pathlib
boot,image,name,path,cpus=sys.argv[1:]
start=time.monotonic_ns()
with open(pathlib.Path(path)/(name+'.tsv'),'xb') as out,subprocess.Popen(['bash',boot,image,name,'',cpus],stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as p:
    seen=set()
    try:
        for line in p.stdout:
            us=(time.monotonic_ns()-start)//1000
            out.write(str(us).encode()+b'\t'+line)
            for tag in (b'Bender Version',b'CPU(s) detected',b'assigned to init',b'[init -> timer]',b'port scan:',b'RDS depot_rom 1 ',b'RDS browser 1 ',b'web_browser started',b'Blink first frame',b'web_browser content frame',b'Error: _alloc_and_map',b'FATAL:'):
                if tag in line and tag not in seen:
                    print(round(us/1e6,3),line[:122].strip())
                    seen.add(tag)
                    out.flush()
            if b'Blink first frame' in seen and b'web_browser content frame' in seen:break
    finally:
        if p.poll() is None:p.terminate()
PY

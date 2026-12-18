#!/bin/bash
set -euo pipefail
sdk=$PWD/build/utils/usr/local/genode/tool/25.05
work=$PWD/build/remote
remote=$(cat "$work/server")
export DISTCC_DIR="$work/state"
mkdir -p "$DISTCC_DIR"
export DISTCC_FALLBACK=0 DISTCC_SKIP_LOCAL_RETRY=1
export DISTCC_HOSTS="@uu.local/5:$remote/driver/serve,lzo"
export DISTCC_SSH="$work/link"
export PATH="$sdk/bin:$work/tools/usr/bin:/usr/bin:/bin"
cd build/blink/out
time python3 - "$work" <<'PY'
import subprocess,shlex,sys,pathlib
obj='obj/v8/v8_base_without_compiler/v8_base_without_compiler_jumbo_5.o'
cmd=shlex.split(subprocess.check_output(['ninja','-t','commands','-s',obj],text=True))
assert cmd[cmd.index('-o')+1]==obj
cmd[cmd.index('-MF')+1]=sys.argv[1]+'/uu-v8.d'
cmd[cmd.index('-o')+1]=sys.argv[1]+'/uu-v8.o'
cmd[0]=pathlib.Path(cmd[0]).name
subprocess.run(['distcc',*cmd],check=True)
subprocess.run(['sha256sum',obj,sys.argv[1]+'/uu-v8.o'])
subprocess.run(['cmp',obj,sys.argv[1]+'/uu-v8.o'],check=True)
PY

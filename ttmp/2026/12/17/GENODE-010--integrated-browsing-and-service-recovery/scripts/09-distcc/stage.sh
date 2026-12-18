#!/bin/bash
# Run from the Genode source root while the build is stopped.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
sdk=$PWD/build/utils/usr/local/genode/tool/25.05
work=$PWD/build/remote
ssh_opts=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8)
mkdir -p "$work"
cd "$work"
remote=$(ssh "${ssh_opts[@]}" uu.local 'mktemp -d /tmp/sculpt-compile.XXXXXXXX')
[[ $remote =~ ^/tmp/sculpt-compile\.[[:alnum:]]+$ ]]
echo "Private worker directory $remote"
apt-get download distcc
dpkg-deb -x distcc_*.deb tools
ssh "${ssh_opts[@]}" uu.local "cd $remote && apt-get download distcc && dpkg-deb -x distcc*.deb tools"
mkdir -p runtime
cp -L /lib/x86_64-linux-gnu/{libc.so.6,libm.so.6,libgmp.so.10,libz.so.1,libzstd.so.1} /lib64/ld-linux-x86-64.so.2 runtime/
rsync -az -e "ssh ${ssh_opts[*]}" runtime uu.local:"$remote/"
cd "$work"
mkdir -p driver
for tool in genode-x86-gcc genode-x86-g++ cc1 cc1plus as; do
 case $tool in
 genode-*) binary=bin/$tool; arg="-B$remote/driver/";;
 cc1*) binary=libexec/gcc/x86_64-pc-elf/14.2.0/$tool;arg=;;
 as) binary=x86_64-pc-elf/bin/as;arg=;;
 esac
 printf '#!/bin/sh\nexec %s/runtime/ld-linux-x86-64.so.2 --library-path %s/runtime %s/sdk/%s %s "$@"\n' "$remote" "$remote" "$remote" "$binary" "$arg" > "driver/$tool"
 chmod +x "driver/$tool"
done
cat > driver/serve <<END
#!/bin/sh
export DISTCCD_PATH=$remote/driver:/usr/bin:/bin
export DISTCC_CMDLIST=$remote/allowed
exec nice -n 10 "$remote/tools/usr/bin/distccd" --inetd --enable-tcp-insecure --log-file $remote/server.log
END
chmod +x driver/serve
printf '%s/driver/%s\n' "$remote" genode-x86-gcc "$remote" genode-x86-g++ > allowed
rsync -az -e "ssh ${ssh_opts[*]}" driver allowed uu.local:"$remote/"
cd "$sdk"
rsync -azRc -e "ssh ${ssh_opts[*]}" bin/genode-x86-{gcc,g++,as} libexec/gcc/x86_64-pc-elf/14.2.0/cc1{,plus} x86_64-pc-elf/bin/as uu.local:"$remote/sdk/"

cd "$work"
printf '%s\n' 'extern "C" unsigned long test(unsigned long a) { return a*13+9; }' > test.ii
cd "$work"
cat > link <<'END'
#!/bin/sh
exec /usr/bin/ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 "$@"
END
chmod +x link
export DISTCC_DIR="$work/state"
mkdir -p "$DISTCC_DIR"
export DISTCC_FALLBACK=0 DISTCC_SKIP_LOCAL_RETRY=1
export DISTCC_HOSTS="@uu.local/5:$remote/driver/serve,lzo"
export DISTCC_SSH="$work/link"
export PATH="$sdk/bin:$work/tools/usr/bin:/usr/bin:/bin"

distcc --show-hosts
cp test.ii sample.cc
genode-x86-g++ -O1 -c sample.cc -o ref.o
distcc genode-x86-g++ -O1 -MMD -MF dist.d -c sample.cc -o dist.o
sha256sum ref.o dist.o
cmp ref.o dist.o
install -m 755 "$here/dispatch" "$work/dispatch"
echo "$remote" > "$work/server"

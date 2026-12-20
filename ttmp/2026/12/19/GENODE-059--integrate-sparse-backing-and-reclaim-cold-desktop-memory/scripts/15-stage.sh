#!/bin/bash
# Stage the fixture replay in the existing private remote directory without a system install.
set -euo pipefail
dir=${1:?directory from mktemp -d /tmp/sculpt59.XXXXXXXX on uu}
[[ $dir =~ ^/tmp/sculpt59\.[[:alnum:]]+$ ]]
here=$(dirname "$(realpath "$0")")
months=$(realpath "$here/../../..")
out=$(mktemp -d "$here/../sources/local/bundle.XXXXXXXX")
mkdir -p "$out"/{bin,lib,firmware,source}
cp /usr/bin/qemu-{system-x86_64,img} "$out/"
ldd /usr/bin/qemu-{system-x86_64,img} |awk '$2=="=>" && $3~/^\//{print $3}'|sort -u |
    xargs cp -Lt "$out/lib/"
cp -L /lib64/ld-linux-x86-64.so.2 "$out/lib/"
cp -L /usr/share/qemu/{kvmvapic.bin,linuxboot_dma.bin} /usr/share/seabios/{bios-256k.bin,vgabios-stdvga.bin} \
    /usr/lib/ipxe/qemu/efi-e1000.rom "$out/firmware"
cp "$(command -v node)" "$out/bin/node"
for binary in qemu-img qemu-system-x86_64; do
    opt=
    if [[ $binary == qemu-system* ]]; then opt="-L $dir/firmware";fi
    printf '#!/bin/bash\nexec %s/lib/ld-linux-x86-64.so.2 --library-path %s/lib %s/%s %s "$@"\n' \
           "$dir" "$dir" "$dir" "$binary" "$opt" > "$out/bin/$binary"
    chmod +x "$out/bin/$binary"
done
# Copy only the recorder, fixture and application build files.
(
    cd "$months"
    cp --parents 17/GENODE-006--*/scripts/{04-monitor.py,10-ram-dataspaces/ram_trace.py} \
       17/GENODE-010--*/scripts/{03-boot.sh,10-serial/{profile.py,fleet_db.py,serial_db.py,schema.sql}} \
       18/GENODE-019--*/scripts/09-replay.py 19/GENODE-049--*/scripts/01-replay.py \
       19/GENODE-042--*/sources/local/staged/desktop-notes/{manifest.json,service.ts,schema.sql} "$out"
)
replay_dir=$(echo "$out"/19/GENODE-049--*)
mkdir -p "$replay_dir/sources/local"
ws=repos/gems/experiments/workspace
(
    cd "$ws"
    mkdir -p "$out/source/$ws/node_modules/@esbuild"
    cp -RL node_modules/esbuild "$out/source/$ws/node_modules/"
    cp -RL node_modules/.pnpm/esbuild@*/node_modules/@esbuild/linux-x64 "$out/source/$ws/node_modules/@esbuild/"
    shopt -s nullglob
    cp --parents studio/{studio,desktop-notes/service.ts,api.ts,deploy.py,build.mjs,relay/{service.ts,store.ts,manifest.json,schema.sql,vault/{service.ts,manifest.json},host/*.mjs}} \
       studio/apps/{tasks,files,indexer,notebook,monitor}/{*.ts,*.tsx,*.html,*.css,manifest.json,*.sql} "$out/source/$ws"
)
(cd "$out"
python3 - <<'PY'
from pathlib import Path
p,=Path('17').glob('GENODE-006--*/scripts/04-monitor.py')
src=p.read_text()
old='subprocess.run(["convert", str(ppm), str(png)], check=True)'
assert src.count(old)==1
p.write_text(src.replace(old, 'from PIL import Image\n            with Image.open(ppm) as im: im.save(png)'))
PY
)
# The generated service has an absolute import. Retarget it and compare the compiled payload.
notes=19/GENODE-042--*/sources/local/staged/desktop-notes
nodepath=$(command -v node)
(cd "$ws"; "$nodepath" studio/build.mjs "$months"/$notes "$out/notes.json")
sed -i "1s|$PWD/$ws/studio/desktop-notes/service.ts|$dir/source/$ws/studio/desktop-notes/service.ts|" "$out"/$notes/service.ts
cp "$here/16-second-host.sh" "$out/"
(cd "$out"; tar -cf - .) | zstd -T2 -2 -c | ssh -o BatchMode=yes uu "cd $dir && zstd -dc |tar -xf -"
ssh -o BatchMode=yes uu "cd $dir && bin/qemu-system-x86_64 --version && bin/qemu-img --version && bin/node -v && ls -d 19/GENODE-049--*/sources/local && cd source/$ws && ../../../../../bin/node studio/build.mjs studio/apps/tasks ../../../../../check.json && ../../../../../bin/node studio/build.mjs ../../../../../19/GENODE-042--*/sources/local/staged/desktop-notes ../../../../../notes-build.json && cmp ../../../../../notes.json ../../../../../notes-build.json"

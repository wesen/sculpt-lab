#!/bin/bash
# Run from the prepared source root. The SSH master lives only for this build.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
old=( "$here"/../../../17/GENODE-010--*/scripts/09-distcc )
work=$(realpath "$here/../sources/local/work")
python3 "$here/06-check-source.py"
test ! -e "$work/depot/cproc/bin"
rule=$work/build/blink/out/obj/genode_browser/browser.ninja
test -s "$rule"
if grep -Eq -- "-DTOOLKIT_QT|QtWebEngineCore" "$rule"; then echo "Unexpected Qt browser flags" >&2; exit 1; fi
remote=$work/build/remote
mkdir -p "$remote"/{state,tools/usr/bin}
cp build/remote/{server,tools/usr/bin/distcc} "$remote/"
mv "$remote/distcc" "$remote/tools/usr/bin/"
install -m755 "${old[0]}/dispatch" "$remote/dispatch"
printf 'manuel:x:%s:%s:builder:/work/build/home:/bin/sh\n' "$(id -u)" "$(id -g)" > "$remote/passwd"
cat > "$remote/link" <<'EOF'
#!/bin/sh
exec /usr/bin/ssh -F /dev/null -S /work/build/remote/uu.sock -o BatchMode=yes -o ProxyCommand=false "$@"
EOF
chmod +x "$remote/link"
# Relative path stays within the UNIX socket name limit.
(cd "$remote" && ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -M -S uu.sock -fN uu.local)
trap '(cd "$remote" && ssh -S uu.sock -O exit uu.local)' EXIT
run() { bash "$here/03-isolate.sh" --remote "$@"; }
run /work/build/remote/link uu.local hostname
run bash -ec '
  cd build/remote
  cxx=/work/build/utils/usr/local/genode/tool/25.05/bin/genode-x86-g++
  echo "unsigned scaled(unsigned x) { return x*3; }" > probe.cc
  "$cxx" -O1 -MMD -MF local.d -c probe.cc -o local.o
  ./dispatch "$cxx" -O1 -MMD -MF remote.d -c probe.cc -o remote.o
  cmp local.o remote.o && sha256sum local.o remote.o
'
# GENODE-010 expects Ninja to have written a log before switching compilers.
cp "${old[0]}/graph.py" "$remote/"
run bash -ec 'cd build/blink/out; test -e .ninja_log || echo "# ninja log v5" > .ninja_log; python3 ../../remote/graph.py'
targets=(genode_browser:browser third_party/blink/genode:document icudtl.dat
  headless_lib_data.pak headless_lib_strings.pak
  gen/third_party/blink/public/resources/blink_resources.pak
  gen/third_party/blink/public/strings/blink_strings_en-US.pak)
run ninja -C build/blink/out -f uu.ninja -n "${targets[@]}" > "$here/../sources/local/planned.log"
tail -1 "$here/../sources/local/planned.log"
run nice -n 10 ninja -C build/blink/out -f uu.ninja -j5 "${targets[@]}"

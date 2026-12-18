"""Generate a private Chromium UDP diagnostic. No compiler runs unless requested."""
import argparse
from pathlib import Path
import shlex
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compile", action="store_true", help="build one wb04 object")
args = parser.parse_args()

root = Path.cwd()
legacy = root / ("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/"
                 "qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
target = "obj/net/net/udp_socket_posix.o"
source = root / "build/native-v8/chromium/net/socket/udp_socket_posix.cc"
out = root / "build/headless-lab/early/net-probe"
probe = Path(__file__).with_name("probe.inc").resolve(strict=True)
instrumented = out / source.name
obj = out / Path(target).name
text = source.read_text()

for marker, replacement in (
    ("namespace net {\n", f'#include "{probe}"\n\nnamespace net {{\n'),
    ("  rv = HANDLE_EINTR(connect(socket_, storage.addr, storage.addr_len));\n",
     "  rv = HANDLE_EINTR(connect(socket_, storage.addr, storage.addr_len));\n"
     "  const int saved_errno = errno;\n"
     "  ProbeUdpConnect(socket_, rv, saved_errno,\n"
     "                  bind_type_ == DatagramSocket::RANDOM_BIND,\n"
     "                  net_log_.source().IsValid());\n"),
):
    if text.count(marker) != 1:
        parser.error(f"expected one UDP anchor {marker.strip()!r}")
    text = text.replace(marker, replacement)

out.mkdir(exist_ok=True)
if out.is_symlink() or instrumented.is_symlink() or obj.is_symlink():
    parser.error("private output must not be a symbolic link")
instrumented.write_text(text)
print("Prepared", instrumented, flush=True)
if not args.compile:
    raise SystemExit(0)

# Query Ninja for one command. Do not schedule a build on the captured tree.
log = (legacy / ".ninja_log").stat()
cmd = shlex.split(subprocess.check_output(
    ["ninja", "-C", legacy, "-t", "commands", "-s", target], text=True))
assert cmd[1:4] == ["-MMD", "-MF", target + ".d"]
assert cmd[-4] == "-c" and cmd[-2:] == ["-o", target]
assert (legacy / cmd[-3]).samefile(source)
assert "-D__GENODE__" in cmd and "-DTOOLKIT_QT" in cmd
# Keep the captured working directory for relative includes and remove both
# original output paths. The one object is emitted outside the captured tree.
subprocess.run([cmd[0], *cmd[4:-4], "-c", instrumented, "-o", obj],
               cwd=legacy, check=True)
after = (legacy / ".ninja_log").stat()
assert (log.st_size, log.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
print("Compiled", obj)
subprocess.run(["sha256sum", obj], check=True)

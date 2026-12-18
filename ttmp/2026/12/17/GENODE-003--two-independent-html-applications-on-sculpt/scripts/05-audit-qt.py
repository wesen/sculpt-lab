"""Run from the retained Genode source build. Read-only, no GN regeneration."""
import re
import shlex
import subprocess
from pathlib import Path

engine = Path("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a")
build = Path(str(engine) + ".build/qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
app = Path("depot/lab/bin/x86_64/html_window/local/html_window")


def run(*args):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def checked(*args):
    result = run(*args)
    result.check_returncode()
    return result.stdout


def audit_elf(path):
    deps = re.findall(r"\(NEEDED\).*?\[(.*?)\]", checked("readelf", "-d", path))
    qt = sorted(item for item in deps if "qt" in item.lower())
    print(path.name, "direct NEEDED", len(deps), "Qt names", len(qt))
    print(" ".join(qt))


audit_elf(app)
audit_elf(engine / "libQt6WebEngineCore.lib.so")
for kind in ("objects", "archives"):
    inputs = shlex.split((build / f"QtWebEngineCore_{kind}.rsp").read_text())
    print(kind, "tokens", len(inputs), "unique", len(set(inputs)),
          "under obj/QtWebEngineCore/", sum("/obj/QtWebEngineCore/" in i for i in inputs))
for line in (build / "args.gn").read_text().splitlines():
    if line.startswith(("is_qtwebengine=", "target_os=", "use_qt=", "use_ozone=",
                        "ozone_platform", "use_glib=", "is_component_build=")):
        print(line)
print("ninja", checked("ninja", "--version").strip())
ninja = ["ninja", "-C", build]
for target in ("content_shell", "headless_shell"):
    trial = run(*ninja, "-n", target)
    print(target, "dry run", trial.returncode)
    for line in trial.stdout.splitlines()[1:4]:
        print(line[:480])
    # Count only distinct named source inputs below the indicated Chromium
    # directory. This excludes generated sources and cannot find missing headers.
    graph = checked(*ninja, "-t", "inputs", target).splitlines()
    for prefix in ("content/shell/", "headless/"):
        files = {}
        for raw in graph:
            anchor = "/src/3rdparty/chromium/" + prefix
            if anchor in raw and raw.endswith((".cc", ".cpp", ".c", ".mm")):
                files[prefix + raw.split(anchor, 1)[1]] = (build / raw).is_file()
        missing = sorted(name for name in files if not files[name])
        print(prefix, "source inputs", len(files), "missing", len(missing))
        if missing:
            print("examples", ", ".join(missing[:4]))

# Correlate the large alignment warning with the source-built allocator.
pa = Path("base/allocator/partition_allocator/src/partition_alloc")
flags = (build / "gen" / pa / "partition_alloc_buildflags.h").read_text()
for line in flags.splitlines():
    if "GLUE_CORE_POOLS" in line or "ENABLE_POINTER_COMPRESSION" in line:
        print(line)
obj = build / "obj" / pa / "allocator_core/partition_address_space.o"
dump = checked("objdump", "-drC", obj)
init = dump.split("PartitionAddressSpace::Init()>:", 1)[1].split("\n\n", 1)[0]
print("PartitionAddressSpace::Init, selected instructions and relocation")
for line in init.splitlines():
    if any(term in line for term in ("0x20000000,", "AllocPages(", "0x10000000,")):
        print(line.strip().replace("\t", " "))

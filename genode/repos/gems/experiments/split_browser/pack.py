"""Place the two-PD application in a private sparse copy of a wb02 Sculpt disk."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
WORK = ROOT / "build/split-browser"
APP = HERE.parent / "web_browser"
BINARY = WORK / "x86_64/app/web_browser/web_browser"
INIT = Path("depot/genodelabs/bin/x86_64/init/2026-10-26")
PKG = Path("depot/lab/pkg/web_browser/local")
RAW = Path("depot/lab/raw/web_browser/local")
BIN = Path("depot/lab/bin/x86_64/web_browser/local/web_browser")
WB02 = "9cef447a268682366023efad18c204e397694964cb686f783175b2fe62997e02"
COMMON = ("PD", "CPU", "RM", "LOG", "Timer", "Rtc")
PRIVATE = ("Gui", "Nic")


def digest(file):
    with file.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def readback(volume, name, source):
    with subprocess.Popen(["debugfs", "-R", f"cat /{name}", volume],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as cmd:
        observed = hashlib.file_digest(cmd.stdout, "sha256").hexdigest()
    if cmd.returncode or not source.stat().st_size or digest(source) != observed:
        raise RuntimeError(f"Disk readback differs for {name}")
    print("Verified", observed, name, flush=True)


def resources():
    # Resolve the additional browser modules from its existing package.
    inputs = {INIT / "init": ROOT / INIT / "init"}
    archives = ["genodelabs/src/init/2026-10-26"]
    for name in (APP / "pkg/archives").read_text().splitlines():
        if "vfs_qtwebengine_shm" in name:
            continue
        archives.append(name)
        if name.startswith("cproc/src/"):
            base = Path("depot") / name.replace("/src/", "/bin/x86_64/")
            files = list((ROOT / base).glob("*.lib.so"))
            if not files:
                raise RuntimeError(f"Missing {base} modules")
            for file in files:
                inputs[base / file.name] = file
    fonts = Path("depot/genodelabs/raw/ttf-bitstream-vera-minimal/2019-02-25")
    for name in ("Vera.ttf", "VeraMono.ttf"):
        inputs[fonts / name] = ROOT / fonts / name
    assets = ROOT / "build/headless-lab/early/browser-depot/lab/raw/web_browser/local"
    for name in ("icudtl.dat", "headless_lib_data.pak", "headless_lib_strings.pak", "fonts.conf"):
        inputs[RAW / name] = assets / name
    return inputs, archives


def child(browser, files, ram_mib, caps, desktop):
    role = "browser" if browser else "renderer"
    nic = "      + dir socket | + lwip | dhcp: yes\n" if browser else ""
    socket = " | socket: /socket" if browser else ""
    mode = " | desktop: yes" if desktop and browser else ""
    cfg = f"""\
+ start content_{role} | ram: {ram_mib}M | caps: {caps}
  + binary web_browser
  + config | browser: {"yes" if browser else "no"}{mode}
    + vfs
      + dir dev
        + dir pipe | + pipe
        + device log | + log
        + device random | + jitterentropy
        + device urandom | + jitterentropy
        + device rtc | + rtc
{nic}      + dir tmp | + ram
      + dir assets
        + rom icudtl.dat
        + rom headless_lib_data.pak
        + rom headless_lib_strings.pak
      + dir fonts
        + rom Vera.ttf
        + rom VeraMono.ttf
      + dir etc
        + dir fonts
          + rom fonts.conf | binary: no
    + libc | stdout: /dev/log | stderr: /dev/log | pipe: /dev/pipe
           | rng: /dev/urandom | rtc: /dev/rtc | pid: {1 if browser else 2}{socket}
      + mmap | align_log2: 21
"""
    if browser:
        cfg += "  + provides | + service Transport\n"
    cfg += "  + route\n"
    for service in COMMON + (PRIVATE if browser else ()):
        cfg += f"    + service {service} | + parent\n"
    if browser and desktop:
        # Preserve the browser -> offer label expected by js_bus.
        cfg += "    + service Report | label: offer | + parent | label: offer\n"
    if not browser:
        cfg += "    + service Transport | + child content_browser\n"
    for name in files:
        mode = "unscoped_label" if name in ("web_browser", "ld.lib.so") else "label"
        cfg += f"    + service ROM | {mode}: {name} | + parent | label: {name}\n"
    return cfg


def check_routes(config, desktop):
    for name in ("content_browser", "content_renderer"):
        def entries(query):
            selector = f"config | + start {name} | {query}"
            return set(subprocess.check_output(
                [ROOT / "tool/hid", "get", selector, config], text=True).splitlines())

        services = entries("+ route | + service | : name")
        modules = entries("+ route | + service ROM | + parent | : label")
        directories = entries("+ config | + vfs | + dir | : name")
        browser = name == "content_browser"
        expected = set(COMMON) | {"ROM"} | ({"Nic", "Gui"} if browser else {"Transport"})
        if desktop and browser:
            expected.add("Report")
            if (entries("+ route | + service Report | : label") != {"offer"} or
                    entries("+ route | + service Report | + parent | : label") != {"offer"} or
                    entries("+ config | : desktop") != {"yes"}):
                raise RuntimeError("Missing desktop offer route or window setting")
        if (services != expected or ("socket" in directories) != browser or
                ("vfs_lwip.lib.so" in modules) != browser or
                (not browser and entries("+ route | + service Transport | + child | : name")
                 != {"content_browser"})):
            raise RuntimeError(f"Unexpected service routes for {name}")
        print(name, "services", sorted(services), "VFS", sorted(directories), flush=True)


def package(desktop=False):
    inputs, archives = resources()
    name = "desk_browser" if desktop else "web_browser"
    dest = WORK / "desktop" if desktop else WORK
    dest.mkdir(parents=True, exist_ok=True)
    if desktop:
        archives.append("lab/raw/desk_browser/local")
    files = {p.name for p in inputs if p.name != "init"}
    files.add("web_browser")
    # ld.lib.so is supplied by the boot system, outside the disk depot.
    files.add("ld.lib.so")
    allowed = files - {"vfs_lwip.lib.so"}
    config = "config\n+ parent-provides\n"
    for service in ("ROM",) + COMMON + PRIVATE + (("Report",) if desktop else ()):
        config += f"  + service {service}\n"
    # Split web_browser/pkg/runtime's budget evenly across two PDs.
    # The whole desktop has 5,872 MiB for init. Preserve Folio's 2 GiB.
    # The supervisor receives the init package's own baseline in addition.
    ram_mib, caps = 2048 // 2, 10000 // 2
    total = 2 * caps + 100
    for browser in (True, False):
        names = sorted(files if browser else allowed)
        config += child(browser, names, ram_mib, caps, desktop)
    proposal = "  + report offer\n" if desktop else ""
    runtime = (f"runtime | ram: {2 * ram_mib + 4}M | caps: {total} | binary: init | "
               f"config: {name}.config\n+ requires\n{proposal}  + gui\n  + nic\n  + rtc\n  + rm\n"
               f"+ content\n  + rom init\n  + rom {name}.config\n")
    runtime += "".join(f"  + rom {name}\n" for name in sorted(files))
    for filename, data in (("runtime", runtime + "-\n"), (name + ".config", config + "-\n"),
                           ("archives", "\n".join(archives) + "\n")):
        (dest / filename).write_text(data)
    for schema, document in ((INIT / "init.hsd", name + ".config"),
                             (Path("repos/gems/src/app/depot_deploy/pkg_runtime.hsd"), "runtime")):
        subprocess.run([ROOT / "tool/hid", "check", "--hsd-dir", ROOT / schema.parent,
                        "--schema", ROOT / schema, dest / document], check=True)
    check_routes(dest / (name + ".config"), desktop)
    print(config, runtime, flush=True)
    raw = Path("depot/lab/raw") / name / "local"
    pkg = Path("depot/lab/pkg") / name / "local"
    return inputs, {BIN: BINARY, raw / (name + ".config"): dest / (name + ".config"),
                    pkg / "runtime": dest / "runtime", pkg / "archives": dest / "archives"}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--desktop", action="store_true",
                      help="Generate checked desk_browser files in build/split-browser/desktop")
    args.add_argument("wb02", type=Path, nargs="?")
    args.add_argument("name", nargs="?", help="New image basename under build/split-browser")
    opts = args.parse_args()
    if opts.desktop:
        if opts.wb02 or opts.name:
            args.error("--desktop produces the package inputs only")
        _, files = package(desktop=True)
        for destination, source in files.items():
            print(destination, "<-", source)
        return
    if not opts.wb02 or not opts.name:
        args.error("Expected wb02 disk and new image basename")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", opts.name):
        args.error("Expected an image basename")
    image = WORK / (opts.name + ".img")
    if image.exists() or image.is_symlink():
        raise FileExistsError(image)
    if digest(opts.wb02) != WB02:
        raise RuntimeError("Expected the verified GENODE-009 wb02 image")
    deps = subprocess.check_output(["readelf", "-d", BINARY], text=True)
    needed = set(re.findall(r"\(NEEDED\).*?\[(.*?)\]", deps))
    if needed != {f"{lib}.lib.so" for lib in ("ld", "libc", "libm", "stdcxx", "expat", "nss3")}:
        raise RuntimeError(f"Unexpected program dependencies: {needed}")
    part = subprocess.check_output(["sgdisk", "-i", "3", opts.wb02], text=True)
    offset = 512 * int(re.search(r"First sector:\s+(\d+)", part)[1])
    inputs, replacements = package()
    subprocess.run(["cp", "--reflink=auto", "--sparse=always", "--no-clobber",
                    opts.wb02, image], check=True)
    volume = str(image) + "?offset=" + str(offset)
    commands = "".join(f"rm /{name}\nwrite {source} /{name}\n"
                       for name, source in replacements.items())
    subprocess.run(["debugfs", "-w", "-f", "-", volume], input=commands, text=True, check=True)
    for name, source in (inputs | replacements).items():
        readback(volume, name, source)
    subprocess.run(["sgdisk", "-v", image], check=True)
    print("Split browser disk", digest(image), image)


if __name__ == "__main__":
    main()

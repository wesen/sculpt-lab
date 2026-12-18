"""Generate a private Genode-only Chromium browser graph, without building it."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXPERIMENTS = HERE.parent
TRANSPORT = EXPERIMENTS / "mojo_transport"
RENDERER = EXPERIMENTS / "mojo_renderer"
BROWSER = EXPERIMENTS / "web_browser"
BLINK = ROOT / "build/blink"
SOURCE = BLINK / "tree"
WORK = ROOT / "build/split-browser/gn"
TREE = WORK / "tree"
OUT = WORK / "out"


def replace_one(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected one occurrence of {before!r}")
    return text.replace(before, after)


def apply_patch(text, patch):
    # The second patch to the same translation unit consumes the first result.
    with tempfile.NamedTemporaryFile(dir=WORK, mode="w") as source:
        source.write(text)
        source.flush()
        result = subprocess.run(["patch", "-s", "--batch", "--fuzz=0", "-o", "-",
                                 source.name, patch], text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{patch}: {result.stderr or result.stdout[-320:]}")
    return result.stdout


def overlays():
    edits = {}
    for project in (TRANSPORT, RENDERER):
        folder = project / "patches"
        for patch in sorted(folder.rglob("*.patch")):
            name = patch.relative_to(folder).with_suffix("")
            if name not in edits:
                origin = TRANSPORT if name.parts[0] in ("include", "platform") else SOURCE
                edits[name] = (origin / name).read_text()
            edits[name] = apply_patch(edits[name], patch)

    for patch in sorted((HERE / "driver").rglob("*.patch")):
        name = patch.relative_to(HERE / "driver").with_suffix("")
        if name not in edits:
            edits[name] = (RENDERER / name).read_text()
        edits[name] = apply_patch(edits[name], patch)

    # Keep public headers in Chromium's include tree. Native headers are only
    # on the source sets that use seL4 and Genode C++ interfaces directly.
    web = Path("genode_browser")
    for old, new in (
        ("include/base/genode_handle.h", "base/genode_handle.h"),
        ("include/transport/ipcz.h", web / "include/transport/ipcz.h"),
        ("include/transport/session.h", web / "include/transport/session.h"),
        ("channel_genode.cc", web / "channel_genode.cc"),
        ("main.cc", web / "entry.cc"),
        ("platform/base/memory/platform_shared_memory_genode.cc",
         web / "platform_shared_memory_genode.cc"),
    ):
        edits[Path(new)] = edits.pop(Path(old))

    for patch in sorted((HERE / "patches").rglob("*.patch")):
        name = patch.relative_to(HERE / "patches").with_suffix("")
        target = "window.cc" if name.name == "main.cc" else name.name
        edits[web / target] = apply_patch((BROWSER / name).read_text(), patch)

    # Chrome's POSIX helpers are still used for local files within a PD.
    # Replace only its two concrete shared-region and mapper implementations.
    base = Path("base/BUILD.gn")
    guard = 'if (is_posix && !is_android && !is_apple) {\n    sources += [\n      "memory/platform_shared_memory_mapper_posix.cc"'
    edits[base] = replace_one((SOURCE / base).read_text(), guard, guard.replace(
        "!is_apple)", '!is_apple && current_toolchain != "//genode:target")'))

    build = (BROWSER / "gn/BUILD.gn").read_text()
    build = replace_one(build, "  deps = [\n", """\
  data_deps = [ ":entry" ]
  deps = [
    ":transport",
    ":window",
    "//mojo/core/embedder",
""")
    edits[web / "BUILD.gn"] = build + "\n" + (HERE / "gn/native.gn").read_text()

    entry = edits[web / "entry.cc"]
    entry = replace_one(entry, '#include "native_launch.h"',
                        '#include "native_launch.h"\n#if defined(GENODE_SPARSE_POOL)\n'
                        '#include "pool.h"\n#endif')
    edits[web / "entry.cc"] = replace_one(entry, "\tbool browser = false;",
        "#if defined(GENODE_SPARSE_POOL)\n\tinit_chromium_pool(env);\n#endif\n"
        "\tbool browser = false;")

    links = {
        Path("native_launch.h"): RENDERER / "include/native_launch.h",
        web / "include/transport/channel.h": TRANSPORT / "include/transport/channel.h",
    }
    for name in ("base", "os", "libports"):
        links[web / "sdk" / name] = ROOT / "repos" / name / "include"
    for name in ("pool.cc", "pool.h"):
        links[web / name] = EXPERIMENTS / "blink/pool" / name
    return edits, links


def materialize():
    edits, links = overlays()
    private = set(edits) | set(links)
    parents = {p for file in private for p in file.parents}
    for rel in sorted(parents):
        directory = TREE / rel
        if directory.is_symlink():
            raise RuntimeError(f"Private directory expected at {directory}")
        directory.mkdir(parents=True, exist_ok=True)
        if not (SOURCE / rel).is_dir():
            continue
        for item in (SOURCE / rel).iterdir():
            child = rel / item.name
            if child not in parents and child not in private:
                links[child] = item
    for name, target in links.items():
        path = TREE / name
        if not path.is_symlink():
            path.symlink_to(target)
        elif path.readlink() != target:
            raise RuntimeError(f"Unexpected link at {path}")
    for name, text in edits.items():
        path = TREE / name
        if path.is_symlink():
            raise RuntimeError(f"Refusing to write through {path}")
        if not path.is_file() or path.read_text() != text:
            path.write_text(text)
    print(f"Private overlay {TREE} with {len(edits)} edited sources and {len(links)} links")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare-only", action="store_true")
    cli.add_argument("--sparse-pool", action="store_true",
                     help="Requires the sparse PartitionAlloc change in build/blink/tree")
    opts = cli.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    materialize()
    if opts.prepare_only:
        return
    args = (BLINK / "out/args.gn").read_text()
    args = replace_one(args, "genode_browser = true",
                       f"genode_sparse_pool = {str(opts.sparse_pool).lower()}")
    subprocess.run([ROOT / "build/native-v8/gn/gn", "gen", OUT, "--threads=1", f"--root={TREE}",
                    f"--dotfile={BROWSER}/gn/browser.gn",
                    f"--script-executable={sys.executable}", f"--args={args}"],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    main()

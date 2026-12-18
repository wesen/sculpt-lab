"""Compile the private GUI sources against the passing Content experiment."""
from pathlib import Path
import runpy
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
RENDER = runpy.run_path(str(HERE.parent / "mojo_renderer/compile.py"))
ROOT = RENDER["ROOT"]
FROZEN = RENDER["WORK"]
WORK = ROOT / "build/split-browser"
APP = HERE.parent / "web_browser"
UI = WORK / "genode_browser"
DRIVER = WORK / "driver"
write_changed = RENDER["write_changed"]


def materialize():
    UI.mkdir(parents=True, exist_ok=True)
    for change in sorted(HERE.rglob("*.patch")):
        tree, *parts = change.relative_to(HERE).with_suffix("").parts
        name = Path(*parts)
        if tree == "patches":
            source, output = APP / name, UI / name.name
        elif tree == "driver":
            origin = FROZEN / "overlay" if parts[0] == "platform" else HERE.parent / "mojo_renderer"
            source, output = origin / name, DRIVER / name
        else:
            raise ValueError(change)
        result = subprocess.run(
            ["patch", "-s", "--batch", "--fuzz=0", "-o", "-", source, change],
            cwd=WORK, text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(f"{name} differs from the tested browser source: {result.stderr}")
        write_changed(output, result.stdout)


def build():
    graph = []
    objects = []

    def unit(source, flags, entry=False):
        stem = "entry" if entry else source.stem
        obj = stem + ".o"
        imports = ["-I" + str(p) for p in (WORK, UI, DRIVER / "include")] + RENDER["includes"]()
        command = shlex.join([flags[0], *imports, *flags[1:]])
        rule = "compile_" + stem
        graph.extend([f"rule {rule}",
                      f"  command = {command} -MMD -MF $out.d -c $in -o $out",
                      "  description = CXX $out",
                      "  depfile = $out.d", "  deps = gcc",
                      f"build {obj}: {rule} {source}"])
        if not entry:
            objects.append(WORK / obj)

    native = RENDER["flags"]("mojo/core/impl_for_embedder")
    native += ["-fexceptions", "-fvisibility=default"]
    native += ["-I" + str(ROOT / "repos" / p) for p in (
        "base/include/spec/x86_64", "base/include/spec/x86", "base/include/spec/64bit",
        "base/include", "os/include", "libports/include")]
    unit(DRIVER / "main.cc", native + ["-frtti"], entry=True)
    unit(DRIVER / "channel_genode.cc", native)
    unit(DRIVER / "platform/base/memory/platform_shared_memory_genode.cc", native)
    unit(UI / "main.cc", native + ["-frtti"])
    for name in ("toolbar.cc", "browser.cc"):
        unit(UI / name, RENDER["headless_flags"]())
    write_changed(WORK / "build.ninja", "\n".join(graph) + "\n")
    subprocess.run(["ninja", "-C", WORK, "-j1", "-k0"], check=True)

    # Replace the local fixture and native files that own live grants.
    # The remaining Chromium objects stay in their original build trees.
    original = FROZEN / "renderer.rsp"
    paths = [Path(p) for p in shlex.split(original.read_text())]
    for obj in ("content_main.o", "channel_genode.o", "platform_shared_memory_genode.o"):
        paths.remove(FROZEN / "obj/genode" / obj)
    output = WORK / "browser.rsp"
    write_changed(output, "".join(shlex.quote(str(p)) + "\n" for p in objects + paths))
    if any(p.stat().st_mtime_ns > output.stat().st_mtime_ns for p in objects + [original]):
        output.touch()
    print("Private objects", len(objects), "inherited link inputs", len(paths))


if __name__ == "__main__":
    materialize()
    build()

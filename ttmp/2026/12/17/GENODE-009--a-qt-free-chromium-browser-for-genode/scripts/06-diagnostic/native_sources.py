"""Select the native branches for the captured Chromium ABI."""
from compile import early, legacy, native_flags, private_change, src, workgen
import subprocess
import sys


def select(name, conditional, native_condition, count=1):
    return private_change(src/name, workgen/"native"/name, conditional, native_condition, count)


# The old UI buildflags select the platform accessibility factories supplied
# by Qt. Genode needs Chromium's Blink tree implementation, as in the fresh
# graph. Keep every public header and object layout unchanged.
ax = "#if !BUILDFLAG(HAS_PLATFORM_ACCESSIBILITY_SUPPORT)"
for name in ("content/public/browser/ax_inspect_factory.cc",
             "content/browser/accessibility/browser_accessibility.cc",
             "content/browser/accessibility/browser_accessibility_manager.cc"):
    select(name, ax, ax + " || defined(__GENODE__)")

# ResourceBundle's locale methods and its native image support now come
# from Chromium. See also resource_bundle_auralinux.cc in extras.list.
select("ui/base/resource/resource_bundle.cc",
       "#if !BUILDFLAG(IS_ANDROID) && !defined(TOOLKIT_QT)",
       "#if !BUILDFLAG(IS_ANDROID)", 2)
select("ui/base/dragdrop/os_exchange_data_provider_factory.cc",
       "#if !defined(TOOLKIT_QT)", "#if !defined(TOOLKIT_QT) || defined(__GENODE__)")

# Select the software surface and the ordinary offscreen GL/Vulkan paths.
# The final Qt-specific function definition is part of the old ABI and stays.
viz = "components/viz/service/display_embedder/"
select(viz + "output_surface_provider_impl.cc", "#if defined(TOOLKIT_QT)",
       "#if defined(TOOLKIT_QT) && !defined(__GENODE__)")
gpu = viz + "skia_output_surface_impl_on_gpu.cc"
original = (src/gpu).read_text()
needle = "#ifdef TOOLKIT_QT\n"
assert original.count(needle) == 3
prefix, rest = original.rsplit(needle, 1)
assert rest.startswith("void SkiaOutputSurfaceImplOnGpu::SetFrameSinkId")
private_change(src/gpu, workgen/"native"/gpu, prefix,
               prefix.replace(needle, "#if defined(TOOLKIT_QT) && !defined(__GENODE__)\n"))

# Recreate only the two aggregate compilation units containing changed
# sources. Each include list comes from the recorded GN-generated file.
for path in native_flags:
    output = early / path
    if "_jumbo_" not in path:
        assert output.is_file(), path
        continue
    old = legacy / path.removeprefix("gen/native/")
    inputs = []
    replacements = []
    for line in old.read_text().splitlines():
        if not line.startswith('#include "'):
            continue
        previous = (legacy / line.split('"')[1]).resolve(strict=True)
        relative = previous.relative_to(src)
        changed = workgen / "native" / relative
        if changed.is_file():
            replacements.append(relative)
            inputs.append(changed)
        else:
            inputs.append(previous)
    assert len(replacements) == 1, (old, replacements)
    output.parent.mkdir(parents=True, exist_ok=True)
    listing = output.with_suffix(".list")
    listing.write_text("".join(str(item)+"\n" for item in inputs))
    subprocess.run([sys.executable, "-B", src/"build/config/merge_for_jumbo.py",
                    "--outputs", output, "--file-list", listing], check=True)
    assert output.read_text().count("#include") == len(inputs)
    print(output.name, len(inputs), "includes. Changed", replacements[0])

# The GN action orders itself after a full libbase.a build. Its Python tool
# needs just the three recorded icon paths and its two adjacent templates.
icon_dir = "ui/touch_selection/vector_icons"
icon_out = workgen / icon_dir
icon_out.mkdir(parents=True, exist_ok=True)
listing = icon_out / "icons.list"
icons = [src/icon_dir/f"text_selection_handle_{part}.icon" for part in ("center", "left", "right")]
listing.write_text(" ".join(map(str, icons)))
subprocess.run([sys.executable, "-B", src/"components/vector_icons/aggregate_vector_icons.py",
                "--working_directory", src/icon_dir, "--file_list", listing,
                "--output_cc", icon_out/"vector_icons.cc", "--output_h", icon_out/"vector_icons.h"],
                cwd=early, check=True)

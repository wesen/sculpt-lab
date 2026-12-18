"""Private TOOLKIT_QT ABI diagnostic, with no Qt host objects or shared output writes."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys
import time

root = Path.cwd()
lab = root / "build/headless-lab"
early = lab / "early"
snapshot = early / "snapshot"
legacy = root / ("depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/"
                 "qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64")
cmd = shlex.split((early / "headless.flags").read_text())
assert cmd[1:3] == ["-MMD", "-MF"] and cmd[-4] == "-c" and cmd[-2] == "-o"
assert "-DTOOLKIT_QT" in cmd and "-D__GENODE__" in cmd
src = (legacy / cmd[-3]).resolve(strict=True).parents[3]
assert src.name == "chromium", src
workgen = early / "gen"
oz = workgen / "ui/ozone"
oz.mkdir(exist_ok=True, parents=True)
if not (oz / "platform_list.h").is_file():
    subprocess.run([sys.executable, src / "ui/ozone/generate_ozone_platform_list.py",
        "--output_cc=" + str(oz / "platform_list.cc"), "--output_h=" + str(oz / "platform_list.h"),
        "--output_txt=" + str(oz / "platform_list.txt"), "--default=headless", "headless"],check=True)
    subprocess.run([sys.executable, src / "ui/ozone/generate_constructor_list.py",
        "--platform_list="+str(oz / "platform_list.txt"), "--output_cc="+str(oz / "constructor_list.cc"),
        "--namespace=ui", "--typename=OzonePlatform", "--typename=ClientNativePixmapFactory",
        "--using=gfx::ClientNativePixmapFactory", '--include="ui/gfx/client_native_pixmap_factory.h"',
        '--include="ui/ozone/public/ozone_platform.h"'],check=True)
if not (workgen / "headless").exists():
    (workgen / "headless").symlink_to(lab / "out/gen/headless")
def flags_for(command):
    assert command[1:3] == ["-MMD", "-MF"] and command[-4] == "-c" and command[-2] == "-o"
    assert "-DTOOLKIT_QT" in command and "-D__GENODE__" in command
    removed = {"-DHEADLESS_USE_PREFS", "-DHEADLESS_USE_POLICY", "-DHEADLESS_ENABLE_COMMANDS"}
    flags = [command[0],"-I"+str(workgen),"-I"+str(snapshot)]
    for option in command[4:-4]:
        if option in removed:
            continue
        if option.startswith("-I") and not option.startswith("-I/"):
            option = "-I"+str((legacy / option[2:]).resolve())
        flags.append(option)
    return flags + ["-I"+str(src / "third_party/fontconfig/src"), "-I"+str(lab / "tree"), "-O1", "-g0"]

default_flags = flags_for(cmd)
native_flags = {}
for line in (early / "platform.flags").read_text().splitlines():
    command = shlex.split(line)
    rel = command[-3].split("/chromium/")[-1]
    native_flags["gen/native/" + rel] = flags_for(command)
# Both files use the same content/browser/browser.ninja cxx rule and flags.
native_flags["gen/native/content/browser/accessibility/browser_accessibility.cc"] = \
    native_flags["gen/native/content/browser/accessibility/browser_accessibility_manager.cc"]

def source_flags(name):
    if name in ("gen/desktop/nss_util.cc", "gen/desktop/nss_api.cc"):
        command = shlex.split((early / "nss.flags").read_text())
        assert command[-3].endswith("/crypto/nss_util.cc")
        return flags_for(command)
    flags = native_flags.get(name, default_flags)
    if name.startswith(("gen/desktop/", "gen/frames/")):
        # Never mix the wb01 Browser_view contract with the desktop build.
        flags = list(flags)
        revision = "wb04" if name.startswith("gen/frames/") else "wb03"
        flags[flags.index("-I" + str(snapshot))] = "-I" + str(early / (revision + "-snapshot"))
    return flags

def private_change(original, output, needle, replacement, count=1):
    text = original.read_text()
    assert text.count(needle) == count, (original, needle)
    text = text.replace(needle, replacement)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.is_file() or output.read_text() != text:
        output.write_text(text)
    return output

# This older print.mojom adds an unsupported preview call. Reject it via
# HeadlessPrintManager's existing Mojo policy for unsupported preview IPCs.
manager = Path("components/printing/browser/headless/headless_print_manager")
header = manager.with_suffix(".h")
private_change(src / header, workgen / header, "  void SetAccessibilityTree(",
    """  void MetafileReadyForPrinting(
      printing::mojom::DidPreviewDocumentParamsPtr params,
      int32_t request_id) override;
  void SetAccessibilityTree(""")
implementation = manager.with_suffix(".cc")
private_change(src / implementation, workgen / implementation, "void HeadlessPrintManager::SetAccessibilityTree(",
    """void HeadlessPrintManager::MetafileReadyForPrinting(
    printing::mojom::DidPreviewDocumentParamsPtr params,
    int32_t request_id) {
  mojo::ReportBadMessage(kUnexpectedPrintManagerCall);
}

void HeadlessPrintManager::SetAccessibilityTree(""")

def source(name):
    if Path(name) == implementation:
        return workgen / implementation
    if name.startswith("gen/"):
        return early / name
    if name == "genode_browser/browser.cc":
        # Captured base/i18n/icu_util.cc resolves this different path key.
        # Change only our own entry source in this private diagnostic.
        needle = "if (!base::PathService::Override(base::DIR_ASSETS, assets) ||"
        return private_change(snapshot / name, early / "browser.cc", needle,
            "if (!base::PathService::Override(base::DIR_QT_LIBRARY_DATA, assets) ||\n"
            "      !base::PathService::Override(base::DIR_ASSETS, assets) ||")
    if name.startswith("genode_browser/"):
        return snapshot / name
    return src / name if (src / name).exists() else lab / "tree" / name

def candidates():
    seen = []
    for line in (lab / "legacy.missing").read_text().splitlines():
        obj, path = line.split(" ", 1)
        if not obj.startswith("obj/headless/"):
            continue
        rel = path.split("/chromium/")[-1]
        if rel.startswith(("headless/app/", "gen/headless/public/", "headless/lib/browser/policy/")):
            continue
        if Path(rel).name in ("headless_crash_reporter_client.cc", "headless_prefs.cc", "headless_policies.cc", "headless_browser_policy_connector.cc"):
            continue
        if rel not in seen:
            seen.append(rel)
    ozone = lab / "out/obj/ui/ozone/platform/headless/headless.ninja"
    for line in ozone.read_text().splitlines():
        if line.startswith("build ") and ": cxx " in line:
            seen.append(line.split()[3].removeprefix("../tree/"))
    return ["genode_browser/browser.cc", "genode_browser/toolbar.cc",
            "gen/ui/ozone/constructor_list.cc", "gen/ui/ozone/platform_list.cc"] + seen

if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("mode", choices=["list", "deps", "syntax", "compile"])
    args.add_argument("sources", nargs="*")
    opts = args.parse_args()
    names = opts.sources or candidates()
    failures = 0
    for name in names:
        flags = source_flags(name)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts
        start = time.monotonic()
        obj = early/"obj"/(name+".o")
        path = source(name)
        newest = path.stat().st_mtime_ns
        if name in {"headless/lib/browser/headless_content_browser_client.cc",
                    "headless/lib/browser/headless_web_contents_impl.cc",
                    "headless/lib/browser/protocol/page_handler.cc",
                    "headless/lib/browser/protocol/headless_devtools_session.cc",
                    str(implementation)}:
            newest = max(newest, (workgen / header).stat().st_mtime_ns)
        if opts.mode == "list":
            print(name, path.is_file())
            continue
        if (opts.mode == "compile" and obj.is_file() and obj.stat().st_size
                and obj.stat().st_mtime_ns > newest):
            continue
        if opts.mode == "deps":
            proc = subprocess.run([*flags, "-MM", "-MG", path], cwd=early, stdout=subprocess.PIPE, text=True)
            missing = [p for p in shlex.split(proc.stdout.replace("\\\n", " "))[1:] if not (early/p).exists()]
            if missing:
                print("Missing", name, *missing, flush=True)
        elif opts.mode == "syntax":
            print("Parsing",name,flush=True)
            proc = subprocess.run([*flags, "-fsyntax-only", "-fmax-errors=4", path],cwd=early)
        else:
            obj.parent.mkdir(exist_ok=True,parents=True)
            print("Compiling",name,flush=True)
            proc = subprocess.run([*flags, "-fmax-errors=4", "-c", path, "-o", obj],cwd=early)
        if proc.returncode:
            failures += 1
        print("Result", name, proc.returncode, "%.2fs" % (time.monotonic()-start),flush=True)
    sys.exit(bool(failures))

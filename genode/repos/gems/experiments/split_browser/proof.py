"""Check one Sculpt split-browser run or the generated native GN graph."""
import argparse
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def graph():
    root = Path(__file__).resolve().parents[4] / "build/split-browser/gn/out"
    genode = root / "obj/genode_browser"
    flags = (root / "toolchain.ninja").read_text()
    require("-D__GENODE__" in flags and "-DTOOLKIT_QT" not in flags,
            "Expected the Genode Chromium toolchain without TOOLKIT_QT")
    rules = {name: (genode / f"{name}.ninja").read_text()
             for name in ("browser", "transport", "entry", "window")}
    archive = next(line for line in rules["browser"].splitlines()
                   if line.startswith("build obj/genode_browser/libbrowser.a: alink "))
    objects = archive.split(" |", 1)[0].split()
    for member in ("browser/browser.o", "browser/toolbar.o", "window/window.o",
                   "transport/channel_genode.o", "transport/platform_shared_memory_genode.o"):
        path = "obj/genode_browser/" + member
        require(path in objects, f"Missing archive member {path}")
        print("Archive", path)
    entry = "obj/genode_browser/entry/entry.o"
    require(f"build {entry}: cxx " in rules["entry"] and entry not in objects,
            "Genode entrypoint must be a direct object")
    print("Direct", entry)
    for name, rule in rules.items():
        require("-DTOOLKIT_QT" not in rule, f"Unexpected Qt configuration in {name}")
        if name != "browser":
            require("-fexceptions" in rule, f"Native exceptions missing for {name}")
    base = (root / "obj/base/base.ninja").read_text()
    for stem in ("mapper", "region"):
        require(f"platform_shared_memory_{stem}_posix.cc" not in base,
                f"Unexpected POSIX {stem} implementation")
    print("PASS GN source selection. Compilation and guest execution need separate checks.")


def guest(path, desktop):
    data = path.read_bytes().decode(errors="replace")
    lines = re.sub(r"\x1b\[[0-9;]*[mK]", "", data).replace("\r", "").split("\n")
    browser = "[init -> runtime -> browser -> content_browser] "
    renderer = "[init -> runtime -> browser -> content_renderer] "

    def once(marker):
        require(sum(marker in row for row in lines) == 1, f"Expected exactly one {marker}")

    cursor = 0

    def after(marker):
        nonlocal cursor
        for i in range(cursor, len(lines)):
            if marker in lines[i]:
                cursor = i + 1
                print(cursor, lines[i])
                return
        raise SystemExit(f"Missing {marker} after line {cursor}")

    for marker in (browser + "Content native endpoint pid=1",
                   renderer + "Content native endpoint pid=2",
                   browser + "Content dispatching renderer argc=",
                   renderer + "Genode ChildThreadImpl accepted Content invitation pipes=3"):
        once(marker)
    for marker in (renderer + "lwIP Nic", renderer + "web_browser offered",
                   "Web grants unknown", "Web grants release", "Web grants live=",
                   "Content rejected POSIX attachment", "FATAL:"):
        require(not any(marker in line for line in lines), f"Unexpected diagnostic {marker}")
    after(browser + "Web split ContentMain role=browser pid=1")
    after(browser + "Content dispatching renderer")
    after(renderer + "Web split ContentMain role=renderer pid=2")
    after(renderer + "Genode ChildThreadImpl accepted Content invitation pipes=3")
    sites = ["genode.org"] if desktop else ["genode.org"] * 3 + ["en.wikipedia.org"]
    size = "1024x932" if desktop else "960x580"
    for generation, site in enumerate(sites, 1):
        after(browser + "Web split browser pid=1 renderer pid=2 status=200")
        after(browser + f"web_browser navigation origin=https://{site} committed=1 net=0")
        after(browser + f"web_browser content frame {size} generation={generation}")
    if desktop:
        for role in ("store", "monitor", "notices", "console"):
            once(f"-> js_{role}] standalone V8")
        once("-> panel] blink Blink first frame")
        after(browser + "web_browser offered page bytes=")
        after("-> js_store] committed bytes=")
        after("-> panel] blink collection revision=")
    else:
        grants = [tuple(map(int, match.groups())) for line in lines if line.startswith(browser)
                  if (match := re.search(r"Web grants cumulative=(\d+) live=(\d+) peak=(\d+) limit=(\d+)", line))]
        require(any(total > limit and 0 < live <= peak <= limit
                    for total, live, peak, limit in grants),
                "No evidence of reuse beyond the grant limit")
        print("Last grant sample (cumulative, live, peak, limit)", grants[-1])
    for role in (browser, renderer):
        samples = [line for line in lines if line.startswith(role + "Web PD sampled peaks")]
        if samples:
            print(samples[-1])
    print("PASS ordered guest events. Inspect the captured frames separately.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--desktop", action="store_true",
                      help="Check first Genode page, offer, confirmed save and Folio update")
    mode.add_argument("--graph", action="store_true", help="Check generated GN files only")
    options = parser.parse_args()
    if options.graph:
        graph()
    elif options.log:
        guest(options.log, options.desktop)
    else:
        parser.error("Expected a serial log or --graph")

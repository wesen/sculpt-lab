"""Compile a pair of private probes on the same ABI as the wb04 guest."""
from pathlib import Path
import argparse
import shlex
import subprocess
import sys

here = Path(__file__).resolve().parent
work = here.parent.parent / "sources/local/heap"
work.mkdir(exist_ok=True, parents=True)
ticket9, = here.parents[2].glob("GENODE-009--*")
sys.path.insert(0, str(ticket9 / "scripts/06-diagnostic"))
from compile import early, legacy, root, src, default_flags

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--syntax", action="store_true")
args = parser.parse_args()


def generate(path, target, flags, cwd, edits):
    text = path.read_text()
    for original, replacement in edits:
        assert text.count(original) == 1, (path, original)
        text = text.replace(original, replacement)
    copy = work / path.name
    copy.write_text(text)
    command = flags + ["-I" + str(here), "-I" + str(path.parent), "-fmax-errors=5"]
    if args.syntax:
        command += ["-fsyntax-only", copy]
    else:
        command += ["-c", copy, "-o", work / target]
    print("Compiling", copy.name, flush=True)
    subprocess.run(command, cwd=cwd, check=True)
    print("PASS", target, flush=True)


renderer = "headless/lib/renderer/headless_content_renderer_client.cc"
generate(src / renderer, "observer.o", default_flags, early, [
    ("namespace headless {", (here / "observer.inc").read_text() + "\nnamespace headless {"),
    ("    content::RenderFrame* render_frame) {",
     "    content::RenderFrame* render_frame) {\n"
     "  if (render_frame->IsMainFrame()) new HeapObserver(render_frame);")
])

obj = "obj/third_party/blink/renderer/controller/controller/controller_jumbo_1.o"
cmd = shlex.split(subprocess.check_output(["ninja", "-t", "commands", "-s", obj],
                                          cwd=legacy, text=True))
assert cmd[0].endswith("genode-x86-g++") and "-DTOOLKIT_QT" in cmd and cmd[-1] == obj
flags = cmd[:cmd.index("-MMD")] + cmd[cmd.index("-MF")+2:-4] + ["-O1", "-g0"]
generate(root / "repos/gems/experiments/blink/renderer/document.cc", "document.o", flags, legacy, [
    ('#include "document.h"', '#include "document.h"\n#include <cstring>\n#include "sample.h"'),
    ("    app->first_paint = false;",
     '    SampleMainHeap("paint", ToScriptStateForMainWorld(app->frame.Get())->GetIsolate());\n'
     "    app->first_paint = false;"),
    ("  auto* isolate = script->GetIsolate();",
     "  auto* isolate = script->GetIsolate();\n"
     '  if (!std::strcmp(topic, "state")) SampleMainHeap("state", isolate);')
])

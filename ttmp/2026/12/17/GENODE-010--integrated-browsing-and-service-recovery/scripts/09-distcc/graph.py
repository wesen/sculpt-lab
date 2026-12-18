"""Run from build/blink/out after GN generation, before switching to distcc."""
from pathlib import Path
import re

# Preserve the original commands for already-built objects. Freeze this
# selection across restarts, including after regenerating the GN graph.
directory = Path("uu")
directory.mkdir(exist_ok=True)
baseline = directory / "local-objects"
if not baseline.exists():
    local = set()
    for line in Path(".ninja_log").read_text().splitlines()[1:]:
        name = line.split("\t")[3]
        if name.startswith("obj/") and name.endswith(".o") and Path(name).exists():
            local.add(name)
    baseline.write_text("".join(name+"\n" for name in sorted(local)))
local = set(baseline.read_text().splitlines())
wrapper = Path("../../remote/dispatch").resolve(strict=True)
tools = Path("toolchain.ninja").read_text()
for rule in ("cc","cxx"):
    block = re.search(rf"^rule {rule}\n(?:  .*\n)+",tools,re.M)[0]
    assert "/genode-x86-g" in block
    tools = tools.replace(block,block.replace("rule ","rule local_",1)
                          + block.replace("command = ",f"command = {wrapper} ",1),1)

def choose(match):
    if match[1] in local:
        return "build "+match[1]+": local_"+match[2]+" "
    return match[0]

def rewrite(match):
    source = Path(match[1])
    contents = source.read_text()
    changed = re.sub(r"^build (obj/\S+\.o): (cxx|cc) ",choose,contents,flags=re.M)
    if changed == contents:
        return match[0]
    dest = directory / source
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(changed)
    return f"subninja {dest}"

tools = re.sub(r"^subninja (obj/\S+\.ninja)$",rewrite,tools,flags=re.M)
(directory / "tools.ninja").write_text(tools)
main = Path("build.ninja").read_text()
assert main.count("subninja toolchain.ninja")==1
Path("uu.ninja").write_text(main.replace("subninja toolchain.ninja","subninja uu/tools.ninja"))
print("Frozen local object paths",len(local))

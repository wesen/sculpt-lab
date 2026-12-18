"""Check the local layout, input and paint proof from mojo_renderer."""
import re
import sys
from pathlib import Path

def check(data):
    rows = re.sub(r"\x1b\[[0-9;]*[mK]", "", data).splitlines()
    for name, pid in (("browser",1),("renderer",2)):
        if rows.count(f"[init -> content_{name}] Content native endpoint pid={pid}") != 1:
            raise ValueError(f"Expected one {name} endpoint")
    expected = [
        "content_browser] Content dispatching renderer argc=",
        "content_renderer] Genode ChildThreadImpl accepted Content invitation pipes=3",
        "content_browser] Content browser committed expected document=1",
        "content_browser] Content browser pid=1 renderer pid=2 title=Genode split 137",
        "content_browser] Content Viz initial red control white sending click",
        "content_browser] Content Viz repaint blue control white after click",
        "Run script execution successful.",
        "RESULT=0",
    ]
    remaining = iter(rows)
    for marker in expected:
        if not any(marker in line for line in remaining):
            raise ValueError("Missing or unordered marker " + marker)
    return [line for line in rows if "Content " in line or line.startswith(("RESULT=", "Run script execution"))]

if __name__ == "__main__":
    print(*check(Path(sys.argv[1]).read_text(errors="replace")), sep="\n")

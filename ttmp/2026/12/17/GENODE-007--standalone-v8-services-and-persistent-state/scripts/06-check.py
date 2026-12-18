"""Check serial evidence for the service proof following a cold boot."""
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[1] / "sources"
live, cold = sys.argv[1:]
versions = ["store","notices","monitor","console","probe"]
for boot in (live, cold):
    raw = (root/f"svc-{boot}.log").read_text()
    text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    # Genode's LOG session breaks the long PD snapshot over two messages.
    text = re.sub(r"\n\[init -> runtime -> panel\] (?=[/\d])", "", text)
    assert "Booting all finished, dropped to user space" in text
    assert "Genode sculpt-" in text
    assert "GPT Partition 3" in text and "'GENODE*'" in text
    assert not re.search(r'child "(js_\w+|panel)" exited', text)
    assert not re.search(r'-> (js_\w+|panel)\] Error:', text)
    for role in versions:
        assert "role=" + role in text, role
    if boot == live:
        assert raw.count("committed bytes=") == 2
        assert "replay revision=1 items=1" in text
        for seq in (1, 2, 3):
            assert f"evaluated seq={seq}" in text
        assert "PASS save replay console isolation edit exact Unicode notification revision=2" in text
        assert "PASS observer initial revision=2 Collection restored" in text
        assert "PASS retained revision=2 across publisher replacement" in text
        assert "replay revision=2 items=1" in text
        for role in ("notices", "store", "monitor"):
            assert text.count("role=" + role) >= 2
            assert "js_" + role + ":1:" in text
        for role in ("probe", "console"):
            assert text.count("role=" + role) == 1
    else:
        assert "PASS restored revision=2 title and note exact" in text
        assert "committed bytes=" not in text
        assert "submit " not in text
    assert "notice revision=2" in text
    assert "restore revision=2 items=1" in text
    samples = re.findall(r"panel\] resources (.*)", text)
    assert samples
    for label in ("js_console","js_store","js_monitor","js_notices","panel"):
        readings = re.findall(label + r":\d+:running:(\d+)/(\d+):(\d+)/(\d+)", text)
        assert readings, label
        assert any(0 < int(used) <= int(ram) and 0 < int(active) <= int(caps)
                   for used, ram, active, caps in readings)
    print(boot, "PASS")
    for line in text.splitlines():
        if re.search(r"^(\[init -> runtime -> (js_\w+|panel)\]|Genode sculpt-|Booting all finished|\[init -> runtime -> ahci-0.part\] GPT Partition 3)", line):
            print(line)
    print("Mapping cache flushes:", text.count("mapping cache full"))
    print("Unimplemented minherit warnings:", text.count("minherit: minherit not implemented"))
    print("Preparation fcntl diagnostics:", text.count("passed to fcntl"))

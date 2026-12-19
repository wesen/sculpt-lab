#!/usr/bin/env python3
"""Run from the Genode source root after Fleet installs Files and Notebook."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("guest")
parser.add_argument("phase", choices=("initial", "recover", "show"))
args = parser.parse_args()
studio = Path("repos/gems/experiments/workspace/studio")
sys.path.insert(0, str(studio.resolve()))
from deploy import exchange

socket = Path("../" + args.guest + ".operator")
name = "Field journal.md"
plain = "Reading list.txt"
original = "Observations · première journée\r\nRain at 07:15.\n"
intermediate = "Field notes · December 18\n\nLight rain on the western slope.\n"
final = "# Field journal\n\n18 December · West ridge\n\nLight rain before sunrise.\nThe first survey began at 07:15.\n\n## Next visit\n\n- Check the north gauge\n- Review the overnight measurements\n"

def call(app, method, value=None, error=None):
    reply, _ = exchange(socket, dict(op="call", id=app, method=method, args=value))
    if error:
        assert reply.get("error") == error, reply
        print(method, "rejected:", error)
        return
    assert "value" in reply, (method, reply)
    return reply["value"]

def transfer(*parts, reject=False):
    command = [studio/"studio", "--socket", socket, *parts]
    r = subprocess.run(command, capture_output=True, text=True)
    if reject:
        assert r.returncode != 0 and "File exists" in r.stderr, r
        print("Existing export destination rejected")
        return
    assert not r.returncode, (r.stdout, r.stderr)
    print(*parts, r.stdout.rstrip())
    return json.loads(r.stdout)["value"]

def write(body, expected):
    return json.dumps(dict(name=name, body=body, expected=expected))

def total():
    return json.loads(call("notebook", "summary"))["total"]

before = total()
with tempfile.TemporaryDirectory() as path:
    source = Path(path)/"input"
    if args.phase == "initial":
        source.write_bytes(original.encode())
        assert transfer("import", source, name) == len(original.encode())
        call("files", "write", write(original, None), error="document changed")
        assert transfer("export", name, Path(path)/"copy") == len(original.encode())
        assert (Path(path)/"copy").read_bytes() == source.read_bytes()
        transfer("export", name, source, reject=True)
        assert call("files", "write", write(intermediate, original)) == len(intermediate.encode())
        assert call("files", "open", name) == "notebook"
        assert call("notebook", "savefile", write(final, intermediate)) == len(final.encode())
        call("files", "write", write("stale", intermediate), error="document changed")
        call("files", "read", "../notes.db", error="document name")
        source.write_bytes(b"Sculpt documentation\nGenode Foundations\n")
        transfer("import", source, plain)
    else:
        assert call("files", "open", name) == "notebook"
    assert call("files", "read", name) == final
    assert transfer("export", name, Path(path)/"final") == len(final.encode())
    assert (Path(path)/"final").read_bytes() == final.encode()
    entries = json.loads(call("files", "list", "/data/Documents"))
    sizes = {e["name"]:e["size"] for e in entries}
    assert sizes[name] == len(final.encode()) and sizes[plain], sizes
    print("Documents", sizes)
    assert total() == before
    print("Private Notebook count unchanged", before)
    print("PASS", args.phase, "reopened and exported", name)

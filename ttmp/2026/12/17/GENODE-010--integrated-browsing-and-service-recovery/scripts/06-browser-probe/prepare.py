"""Instrument a private browser.cc copy from wb04 or the corresponding clean host."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--layout", type=Path, help="optional trusted layout.inc")
args = parser.parse_args()
probe = Path(__file__).with_name("probe.inc").resolve(strict=True)
includes = f'#include "{probe}"\n'
layout = ""
if args.layout:
    includes += f'#include "{args.layout.resolve(strict=True)}"\n'
    layout = "        SnapshotLayout(web_contents());\n"

source = args.source.read_text()
for marker, replacement in (
    ("namespace genode_browser {\n", includes + "\nnamespace genode_browser {\n"),
    ("    Observe(page->web_contents());\n",
     "    Observe(page->web_contents());\n    probe_.Attach(web_contents());\n"),
    ("  const Browser_view& view_;\n",
     "  LoadProbe probe_;\n  const Browser_view& view_;\n"),
    ('    std::fprintf(stderr, "web_browser navigation origin=%s committed=%d net=%d\\n",\n'
     '                 url::Origin::Create(handle->GetURL()).Serialize().c_str(),\n'
     '                 handle->HasCommitted(), error);\n', ""),
    ("    const bool down = e.type == Browser_event::Key_down;\n",
     "    const bool down = e.type == Browser_event::Key_down;\n"
     "    if (code == ui::DomCode::F8) {\n"
     "      if (down) {\n"
     "        probe_.Snapshot();\n" + layout +
     "      }\n"
     "      return;\n"
     "    }\n"),
):
    if source.count(marker) != 1:
        parser.error(f"expected a single match for {marker.splitlines()[0]!r}")
    source = source.replace(marker, replacement)
if args.output.is_symlink() or args.output.resolve() in (args.source.resolve(), probe):
    parser.error("choose a separate output file")
# Always renew the timestamp. The wb04 compiler checks only the .cc mtime.
args.output.write_text(source)

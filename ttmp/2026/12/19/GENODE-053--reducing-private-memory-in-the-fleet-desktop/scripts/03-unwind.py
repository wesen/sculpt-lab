#!/usr/bin/env python3
"""Move non-relocated exception data into the x86-64 application text segment."""
from pathlib import Path
import sys
layout=Path("repos/base/src/ld/genode_dyn.ld").read_text()
begin=layout.index("  /* Exception handling  */")
end=layout.index("  /* .ARM.extab",begin) if "  /* .ARM.extab" in layout else layout.index("  /* .ARM.exidx",begin)
block=layout[begin:end]
assert block.count(": rw")==1 and ".gcc_except_table" in block
layout=layout[:begin]+layout[end:]
pos=layout.index("  .eh_frame_hdr :")
layout=layout[:pos]+block.replace(": rw",": ro")+layout[pos:]
Path(sys.argv[1]).write_text(layout)

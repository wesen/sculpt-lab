"""Select numbered guest log lines for the ticket. Run checks on the full log first."""
from pathlib import Path
import re
import sys

samples = {}
records = {}
for number, raw in enumerate(Path(sys.argv[1]).read_text(errors="replace").splitlines(), 1):
    line = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    if match := re.search(r"manager\] duo (html_alpha|html_beta|depot_rom) bytes=", line):
        samples[match[1]] = (number, line)
        if "--series" in sys.argv and match[1] != "depot_rom":
            records[number] = line
    if "native closing" in line:
        for index, sample in samples.values():
            records[index] = sample
        samples.clear()
    if re.search(r'html_(alpha|beta)\]|child "html_(alpha|beta)"|illegal (READ|WRITE)|'
                 r'_Fault_UserException|exception .*pager_object|mapping cache full', line):
        records[number] = line

for number, line in sorted(records.items()):
    print(number, line)

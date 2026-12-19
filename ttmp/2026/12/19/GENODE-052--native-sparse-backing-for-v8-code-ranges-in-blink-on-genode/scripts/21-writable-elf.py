#!/usr/bin/env python3
"""Report section placements and relocation targets for the staged x86-64 Fleet binaries."""
from pathlib import Path
import re
import subprocess

# sparse52 full checkpoint, excluding Atlas and the later Tasks relaunch.
totals={}
for app,instances in (("blink_window",6),("js_service",8)):
    file=Path("depot/lab/bin/x86_64")/app/"local"/app
    def elf(flag):
        return subprocess.check_output(["readelf","-W",flag,file],text=True)
    segments=[l.split() for l in elf("-l").splitlines() if l.strip().startswith("LOAD ")]
    rw,=[(int(row[2],16),int(row[5],16)) for row in segments if row[6]=="RW"]
    dynamic=elf("-d")
    assert "(RELR)" not in dynamic and "(REL)" not in dynamic
    relocs=[int(x,16) for x in re.findall(r"^([a-fA-F0-9]+)\s+\S+\s+R_X86_64_",elf("-r"),re.M)]
    assert relocs
    print(app,instances,"processes, RW segment",rw[1],"bytes,",len(relocs),"relocations")
    sections=elf("-S")
    for name in [".eh_frame",".gcc_except_table",".data.rel.ro"]:
        m=re.search(r"\[\s*\d+\]\s+"+re.escape(name)+r"\s+PROGBITS\s+(\w+)\s+\w+\s+(\w+)",sections)
        if not m:
            continue
        addr,n=[int(x,16) for x in m.groups()]
        assert rw[0]<=addr and addr+n<=sum(rw)
        hits=sum(addr<=target<addr+n for target in relocs)
        print(" ",name,n,"bytes each,",hits,"relocation targets")
        totals[name]=totals.get(name,0)+n*instances
for name,n in totals.items():
    print(name,"total",n,"bytes",round(n/(1<<20),4),"MiB")

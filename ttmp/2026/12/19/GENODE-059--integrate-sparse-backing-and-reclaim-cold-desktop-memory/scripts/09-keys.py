#!/usr/bin/env python3
"""Deliver PS/2 keys to the focused Desktop Notes process via the existing fixture."""
from pathlib import Path
import runpy, sys
script=next(Path(__file__).resolve().parents[2].glob("GENODE-049--*/scripts/01-replay.py"))
owner=sys.argv[1]=='manual59'
state=runpy.run_path(str(script))
hmp=state['hmp']
def lines():
    return [line.split('] ',1)[-1] for line in state['log'].read_text(errors='replace').splitlines()
            if '-> desktop_notes_ui]' in line and any(m in line for m in ['ADTIME ','ADMODE ','PRESS59 '])]
state['setup']()
try:
    assert not lines(),lines()
    def send(key):
        start=len(lines())
        hmp("sendkey "+key)
        state["wait"](lambda:len(lines())>start)
    if owner:
        send('f6')
        assert len(lines())==1 and 'PRESS59 gc_us=' in lines()[0]
    else:
        send('f7')
        state['wait'](lambda:len(lines())>=2)
        send('f8')
        state['wait'](lambda:len(lines())>=4)
        send('f10')
        send('f9')
        state['wait'](lambda:len(lines())>=7)
        send('f9')
        assert 'reset=0' in lines()[0] and 'reset=1' in lines()[2]
        assert any('periodic=1 pulses=16' in x for x in lines())
        assert any('ADTIME 3 reset=1' in x for x in lines())
        assert 'periodic=0' in lines()[-1]
    print('\n'.join(lines()),flush=True)
    state['inputs']()
finally:
    hmp("quit")

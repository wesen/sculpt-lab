#!/usr/bin/env python3
"""Use Atlas PS/2 calibration and GENODE-006 HMP to drive an actual guest."""
from pathlib import Path
import runpy,sys
here=Path(__file__).resolve().parent
helpers=runpy.run_path(str(next((here.parents[2]/'18').glob('GENODE-019--*/scripts/09-replay.py'))))
helpers['do'].__globals__['logs']=here.parent/'sources/local'
for action in sys.argv[2:]:
    if action.startswith('click:'):
        x,y=map(int,action.split(':')[1:])
        helpers['at'](x,y)
        helpers['click']()
    else:
        helpers['do'](action)

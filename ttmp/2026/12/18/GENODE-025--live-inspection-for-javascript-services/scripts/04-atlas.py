"""Use the same calibrated mouse and keyboard as the Atlas desktop test."""
import runpy, sys
from pathlib import Path
day=Path(__file__).resolve().parents[2]
logs=next(day.glob('GENODE-021--*/sources/local'))
guest=sys.argv[1]
driver=runpy.run_path(str(next(day.glob('GENODE-019--*/scripts/09-replay.py'))))
driver['do'].__globals__.update(logs=logs,log=logs/(guest+'.serial'))
do,at,click,shot,waitfor=[driver[k] for k in ('do','at','click','shot','waitfor')]
def press(x,y):
    at(x,y)
    click()
for action in sys.argv[2:]:
    if action=='activity':press(1150,208)
    if action=="storage":press(658,658)
    if action=='graph':
        press(1610,21)
        do('wait:0.5','text:application','wait:0.5','sendkey ret','wait:0.8')
    shot(action)

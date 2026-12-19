"""Use the same calibrated mouse and keyboard as the Atlas desktop test."""
import runpy, sys, time
from pathlib import Path
day=Path(__file__).resolve().parents[2]
logs=next(day.glob('GENODE-026--*/sources/local'))
guest=sys.argv[1]
deadline=time.monotonic()+300 # same startup guard as Atlas
while not (logs/(guest+'.serial')).is_file():
    if time.monotonic()>deadline: raise SystemExit('missing guest log')
    time.sleep(.2)
driver=runpy.run_path(str(next(day.glob('GENODE-019--*/scripts/09-replay.py'))))
driver['do'].__globals__.update(logs=logs,log=logs/(guest+'.serial'))
do,at,click,shot,waitfor=[driver[k] for k in ('do','at','click','shot','waitfor')]
def press(x,y):
    at(x,y)
    click()
for action in sys.argv[2:]:
    if action=='open':
        waitfor('DESK mounted notes')
        do('sendkey f12','wait:1')
    if action=='toggle':press(624,472)
    shot(action)

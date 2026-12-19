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
    if action=='open':
        waitfor("DESK mounted notes")
        do('sendkey f12','wait:1')
    if action=='choose':press(655,394)
    if action=='draft':
        press(940,549)
        do('sendkey ctrl-end','sendkey ret','text:Atlas edit.','wait:0.5')
    if action=='save':press(1280,902)
    if action=='reload':press(924,829)
    if action=='reopen':press(1340,157)
    shot(action+'-again' if (logs/(guest+'-'+action+'.png')).exists() else action)

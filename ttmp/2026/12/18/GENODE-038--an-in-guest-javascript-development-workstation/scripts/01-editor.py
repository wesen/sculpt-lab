#!/usr/bin/env python3
"""Start on the 1920x1080 Sculpt overview after 036 05-exercise install. No package transport."""
import sys,runpy,time
from pathlib import Path
day=Path(__file__).resolve().parents[2]
logs=next(day.glob('GENODE-036--*/sources/local'))
g=runpy.run_path(str(next(day.glob('GENODE-019--*/scripts/09-replay.py'))))
at,click,do,drag=(g[k] for k in ('at','click','do','drag'))
do.__globals__['logs']=logs
def button(x,y):
    at(x,y)
    click()
def waitfor(marker):
    deadline=time.monotonic()+300 # GENODE-010 boot guard
    while marker not in (logs/(sys.argv[1]+'.serial')).read_text(errors='replace'):
        if time.monotonic()>deadline:raise RuntimeError(marker)
        time.sleep(.25)
def snap(name):do('wait:0.6','shot:'+name)
def keys(*names):
    for name in names:do('sendkey '+name,'wait:0.17')
waitfor('Studio view console')
do('sendkey f12','wait:1')
button(53,20)
button(150,77)
snap('permissions')
button(85,295)
waitfor('Fleet monitor install')
button(70,77)
do('text:monitor','sendkey ret')
waitfor('Studio view monitor')
keys('esc')
button(1440,332)
button(1130,466)
keys('home','9')
button(1690,384)
snap('diagnostic')
button(1130,466)
keys('home','delete')
button(1690,384)
waitfor('Studio view dev_counter')
button(1050,418)
at(1220,223)
drag(-824,0)
button(1690,750)
snap('first-release')
button(1207,576)
keys('end','backspace','5')
button(1517,597)
keys('home',*['right']*8)
do('text:plus','sendkey spc')
button(1690,384)
waitfor('Fleet dev_counter reload version=2')
button(225,418)
button(1690,750)
snap('second-release')
waitfor('Fleet dev_counter value 5')
print('PASS JS service and view edited in guest')

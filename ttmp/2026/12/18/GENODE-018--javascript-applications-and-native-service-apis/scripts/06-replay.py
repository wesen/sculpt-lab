"""Reuse the Atlas PS/2 calibration on a Notes guest with a generated fixture."""
from pathlib import Path
import runpy, sys, time
ticket=Path(__file__).resolve().parents[1]
atlas=next(ticket.parent.glob("GENODE-019--*/scripts/09-replay.py"))
guest=sys.argv[1]
driver=runpy.run_path(str(atlas))
logs=ticket/"sources/local"
log=logs/(guest+".serial")
deadline=time.monotonic()+300  # Same guard as the Atlas boot driver
while not log.is_file():
    if time.monotonic()>deadline: raise SystemExit("Missing guest log")
    time.sleep(.2)
driver["do"].__globals__.update(logs=logs,log=log)
do,waitfor,at,click,shot=(driver[name] for name in ("do","waitfor","at","click","shot"))
def initial():
    waitfor("DESK mounted notes")
    waitfor("notes view revision=1")
    do("sendkey f12","wait:1")
    shot("open")
def save():
    at(794,560); click()
    do("sendkey ret","sendkey ret","text:Saved in Atlas.","wait:0.4")
    shot("draft")
    at(1282,211); click()
    waitfor("notes view revision=2")
    shot("saved")
def reopen():
    at(792,635);click()
    do("text:Discard this draft.","wait:0.4")
    shot("dirty")
    old=log.stat().st_size
    do("sendkey ctrl-q")
    waitfor("notes restarting notes version=",old)
    waitfor("notes view revision=2",old)
    waitfor("DESK mounted notes",old)
    shot("restored")
def close():
    old=log.stat().st_size
    at(1340,157);click()
    waitfor("notes restarting notes version=",old)
    waitfor("notes view revision=2",old)
    shot("titlebar")
for action in sys.argv[2:]:
    {"initial":initial,"save":save,"reopen":reopen,"close":close}[action]()

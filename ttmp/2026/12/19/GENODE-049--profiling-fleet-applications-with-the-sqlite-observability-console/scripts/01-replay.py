#!/usr/bin/env python3
"""Fixture-only replay. Run from the Genode checkout in tmux."""
from pathlib import Path
import argparse, json, os, re, shlex, sqlite3, subprocess, sys, time
here=Path(__file__).resolve().parent
out=here.parent/"sources/local"
base=here.parents[2]
serial=next(base.glob("17/GENODE-010--*/scripts/10-serial"))
release=next(here.parents[1].glob("GENODE-042--*/sources/local"))
sys.path.insert(0,str(serial))
from fleet_db import snapshot, stamp, children

studio=Path("repos/gems/experiments/workspace/studio")
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("name")
parser.add_argument("image",type=Path)
parser.add_argument("--pause",action="store_true",help="leave guest running for input calibration")
parser.add_argument("--hold-stop",action="store_true",help="sample the stopped state for the same interval as idle apps")
parser.add_argument("--status-calls",type=int,help="time repeated fixture Vault status calls before starting the GUI apps")
args=parser.parse_args()
name=args.name
assert re.fullmatch("[a-zA-Z0-9_-]+",name)
dbfile=serial.parents[1]/"sources/local/serial"/(name+".db")
overlay=out/(name+".qcow2")
log=out/(name+".serial")
sock="../"+name+".operator"
os.umask(0o077)
def wait(fn):
    end=time.monotonic()+300  # original GENODE-010 boot guard
    while not (result:=fn()):
        if time.monotonic()>end or subprocess.run(["tmux","has-session","-t","="+name],stderr=subprocess.DEVNULL).returncode:
            raise RuntimeError("guest failed or timed out at "+str(fn))
        time.sleep(.2)
    return result
def spawn(session,command,path):
    cmd="umask 077; exec "+shlex.join(list(map(str,command)))+" >"+shlex.quote(str(path))+" 2>&1"
    subprocess.run(["tmux","new-session","-d","-s",session,"-c",os.getcwd(),cmd],check=True)
def op(*argv):
    return json.loads(subprocess.check_output([studio/"studio","--socket",sock,*argv]))
def hmp(*actions):
    subprocess.run([sys.executable,"-B",next(base.glob("17/GENODE-006--*/scripts/04-monitor.py")),"--frames",out,name,*actions],check=True)
def capture(label):
    begin=stamp(db)
    report=op("inspect","vault")["report"]
    end=stamp(db)
    snapshot(db,label,begin,end,report)
    print(label,[(x[0],x[4]) for x in children(report)],flush=True)
def action(label,fn):
    t=stamp(db)
    fn()
    with db:
        db.execute("INSERT INTO fleet_actions VALUES(?,?,?,NULL)",(label,t,stamp(db)))
def idle(label):
    # Ten full sampler periods including multiple 250 ms timers.
    action(label,lambda:time.sleep(10))
def launch(app,phase=None):
    count=db.execute("select count(*) from fleet_events where app=? and kind='present' and frame=1",(app,)).fetchone()[0]
    action("start_"+app,lambda:op("start",app))
    wait(lambda: db.execute("select count(*) from fleet_events where app=? and kind='present' and frame=1",(app,)).fetchone()[0]>count)
    if app=="relay":
        wait(lambda:db.execute("select count(*) from fleet_events where kind='app_ready' and app='relay'").fetchone()[0])
    wait(lambda:any(x[0]==app+"_ui" for x in children(op("inspect","vault")["report"])))
    capture(phase or app)
def setup():
    global sock,db
    for path in [dbfile,overlay,log,Path(sock),Path(sock+".ctl")]:
        if path.exists(): raise FileExistsError(path)
    spawn(name,["flock","-n","/tmp/genode-fleet.lock",sys.executable,"-B",serial/"profile.py",name,
        "--fleet","--image",args.image.resolve(),"--overlay",overlay,"--cpus","2","--ram","12288","--memfd","--block-stats"],log)
    wait(lambda:log.exists() and b"Fleet ready packages=" in log.read_bytes() and b"DESK frame=1 " in log.read_bytes())
    # Match the recorder WAL mode and the 30 s operator deadline.
    db=sqlite3.connect(dbfile,timeout=30)
    db.execute("PRAGMA synchronous=NORMAL")
    action("dismiss",lambda:hmp("sendkey f12"))
    action("install",lambda:[op("install",p) for p in [studio/"relay/vault",studio/"relay",release/"staged/desktop-notes",
        *(studio/"apps"/a for a in ["tasks","monitor","notebook","indexer","files"])]])
    op("start","vault")
    spawn(name+"-link",["node",studio/"relay/host/bridge.mjs","--socket",sock,"--fixture"],out/(name+".bridge"))
    sock+=".ctl"
    wait(lambda:Path(sock).is_socket())
    capture("vault")
    if args.status_calls:
        # Use the CLI's transport in process. Elapsed time comes from the
        # guest manager's existing send/receive timestamps, not Python.
        sys.path.insert(0,str(studio))
        from deploy import exchange
        try:
            request=dict(op="call",id="vault",method="status",args=None)
            first=exchange(sock,request)[0]
            if "value" not in first: raise RuntimeError("vault status probe failed")
            action("warm_status",lambda:None)
            for _ in range(args.status_calls):
                if exchange(sock,request)[0]!=first: raise RuntimeError("status changed")
            capture("after_status")
        finally:
            hmp("quit")
            db.close()
        return
    idle("idle_vault")
    launch("relay")
    idle("idle_relay")
    launch("desktop_notes")
    idle("idle_notes")
    if args.pause:
        print("Paused for calibration",flush=True)
def inputs():
    # The release uses a 1920x1080 display. Capture the note input placeholder
    # and the empty list text, away from the pointer and blinking caret.
    from PIL import Image
    import runpy,socket
    replay=runpy.run_path(str(next(base.glob("18/GENODE-019--*/scripts/09-replay.py"))))
    replay["do"].__globals__.update(guest=name,logs=out)
    # Open only while measuring. The calibrated move commands also use HMP.
    def observe(label,commands,box):
        path=out/(name+".ppm")
        with socket.socket(socket.AF_UNIX) as s:
            s.connect("../"+name+".sock")
            s.settimeout(30)
            def command(line=None):
                if line:s.sendall((line+"\n").encode())
                reply=bytearray()
                while not reply.endswith(b"(qemu) "):
                    chunk=s.recv(4096)
                    if not chunk:raise RuntimeError("HMP disconnected")
                    reply.extend(chunk)
            command()
            def frame():
                command("screendump "+str(path))
                with Image.open(path) as im:
                    if im.size!=(1920,1080):raise RuntimeError("unexpected display")
                    return im.crop(box).tobytes()
            before=frame()
            if frame()!=before:raise RuntimeError("unstable region "+label)
            start=lower=stamp(db)
            for c in commands:command(c)
            while True:
                t=stamp(db)
                if frame()!=before:break
                lower=t
                if t-start>30_000_000:raise RuntimeError("unchanged region "+label)
            end=stamp(db)
            print(label,lower-start,end-start,flush=True)
            with db:db.execute("INSERT INTO fleet_actions VALUES(?,?,?,?)",(label,start,end,lower))
            with Image.open(path) as im:im.save(out/(name+"-"+label+".png"))
    replay["at"](1170,332)
    replay["click"]()
    observe("key",["sendkey x 20"],(1045,312,1140,344))
    replay["at"](1690,394)
    observe("pointer",["mouse_button 1","mouse_button 0"],(1160,506,1570,550))
    # Allow the note to be persisted before checking the final page.
    hmp("wait:1","shot:"+name+"-notes")
def finish():
    inputs()
    launch("tasks")
    launch("files")
    idle("idle_apps")
    capture("apps")
    launch("monitor")
    idle("idle_monitor")
    capture("full")
    hmp("shot:"+name+"-full")
    action("stop_tasks",lambda:op("stop","tasks"))
    wait(lambda:not any(x[0].startswith("tasks") for x in children(op("inspect","vault")["report"])))
    capture("stopped")
    if args.hold_stop:
        idle("idle_stopped")
        capture("held")
    launch("tasks","relaunch")
    idle("idle_repeat")
    capture("repeat")
    op("call","vault","lock","null")
    hmp("quit")
    db.close()
if __name__=="__main__":
    setup()
    if not args.pause and not args.status_calls:finish()

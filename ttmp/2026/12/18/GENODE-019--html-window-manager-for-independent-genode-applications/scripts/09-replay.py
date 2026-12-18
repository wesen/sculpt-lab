"""Use the same PS/2 mouse and key path as interactive users. Start on the Sculpt dashboard."""
from pathlib import Path
import subprocess, sys, time
ticket=Path(__file__).resolve().parents[1]
monitor=next(ticket.parents[1].glob('17/GENODE-006--*/scripts/04-monitor.py'))
logs=ticket/'sources/local'
guest=sys.argv[1]
log=logs/(guest+'.serial')
def do(*actions):
    subprocess.run([sys.executable,'-B',monitor,'--frames',logs,guest,*actions],check=True)
def waitfor(text,start=0):
    deadline=time.monotonic()+300 # GENODE-010 boot guard
    while text not in log.read_bytes()[start:].decode(errors="replace"):
        if time.monotonic()>deadline: raise SystemExit('Missing '+text)
        time.sleep(.2)
def shot(name):
    do('wait:0.55','shot:'+guest+'-'+name)
def click():
    do('mouse_button 1','wait:0.1','mouse_button 0','wait:0.35')
def delta(x,y):
    # The PC event_filter LUT saturates at 26 PS/2 counts and adds 49 pixels.
    # Split motion below PS/2's 127-count limit. Derive small displacements
    # as the difference of two saturated events.
    def steps(offset):
        if not offset: return []
        s=1 if offset>0 else -1
        n=abs(offset)
        if n<75: return [s*(n+27),-s*27]
        k=(n+149)//150
        return [s*(n//k+(i<n%k)-49) for i in range(k)]
    from itertools import zip_longest
    for a,b in zip_longest(steps(x),steps(y),fillvalue=0):
        do(f'mouse_move {a} {b}','wait:0.075')
def at(x,y):
    # 14 * 159 exceeds the output width. The measured +16,+9 lands on Atlas.
    do(*(['mouse_move -110 -110','wait:0.045']*14),'wait:0.2')
    if x==53 and y==20: do('mouse_move 16 9')
    else:
        delta(x,0 if y==20 else y)
        if y==20: do('mouse_move 0 9')
    do('wait:0.23')
def drag(dx,dy):
    do('mouse_button 1','wait:0.22')
    delta(dx,dy)
    do('wait:0.2','mouse_button 0','wait:0.5')
def show():
    at(53,20); click();shot('menu')
    do('text:ske','wait:0.35');shot('search')
    do('sendkey ret','wait:0.6')
    waitfor('DESK mounted pad')
def main():
    for marker in ['web_browser content frame','DESK mounted web','DESK mounted folio','blink first frame panel']:
        waitfor(marker)
    do('sendkey f12','wait:1.2')
    shot('desktop')
    show()
    at(1179,635)
    do('mouse_button 1','wait:0.2','mouse_move 101 41','wait:0.35')
    shot('outline')
    do('mouse_button 0','wait:0.7')
    waitfor('SKETCH accepted')
    delta(-599,-215)
    do('mouse_button 1','wait:0.13','mouse_move 81 -91','wait:0.13','mouse_move 30 51',
       'wait:0.14','mouse_move 37 -36','wait:0.13','mouse_move 91 90','wait:0.12','mouse_button 0')
    shot('drawing')
    at(306,20);click();shot('hidden')
    click();shot('restored')
    at(203,20);click();shot('raised')
    at(1170,266);drag(-780,0);shot('clip')
    at(53,20);click();shot('overlap')
    do('sendkey esc','wait:0.4')
    at(100,500);click();shot('mark')
    do('sendkey delete','wait:0.4');shot('clear')
    waitfor('SKETCH clear')
    at(524,266);click();waitfor('SKETCH close');shot('closed')
    print('PASS',guest)

def qualify(mode):
    for marker in ['web_browser content frame','DESK mounted web','DESK mounted folio','blink first frame panel']:
        waitfor(marker)
    do('sendkey f12','wait:1.2')
    shot('desktop')
    if mode=='css': return
    show()
    start=log.stat().st_size
    do('sendkey delete')
    waitfor('SKETCH stall test')
    waitfor('DESK registered pad', start)
    shot('pad-back')
    at(53,20);click()
    do('sendkey z')
    waitfor('DESK JS stall test')
    start=log.stat().st_size
    waitfor('DESK shell ready', start)
    waitfor('DESK mounted web', start)
    waitfor('DESK mounted folio', start)
    shot('shell-back')

if __name__=='__main__':
    if len(sys.argv)==2: main()
    else: qualify(sys.argv[2])

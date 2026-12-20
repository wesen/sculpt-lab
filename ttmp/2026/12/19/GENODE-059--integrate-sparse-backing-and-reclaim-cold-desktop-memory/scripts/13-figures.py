#!/usr/bin/env python3
"""Render the report from the two compact JSON exports. No guest required."""
import json,statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
out=Path(__file__).resolve().parents[1]/'sources'
data=json.loads((out/'ui-libc.json').read_text())
earlier=json.loads((out/'synthesis.json').read_text())
runs=data['runs']
slab1,jem1,jem2,slab2=data['order']
pairs=[(jem1,slab1),(jem2,slab2)]
mib=2**20
def rows(t,s):return runs[t]['samples'][s]
def total(t,s,kind):
    return sum(x['pd'] for x in rows(t,s).values() if x['binary']==kind)
def delta(t):
    points=runs[t]['samples']
    pair=sum(points['full'][k]['pd'] for k in ('tasks','tasks_ui'))
    other=sum(r['pd']-points['full'][k]['pd'] for k,r in points['held'].items())
    return pair,other,pair-other
def views(t,s='full'):
    return {k:v['pd']/mib for k,v in rows(t,s).items() if v['binary']=='blink_window'}
for j,s in pairs:
    for key in ('full','held','repeat'):
        assert set(views(j,key))==set(views(s,key))
        assert total(j,key,'js_service')==total(s,key,'js_service')
        assert all(views(j,key)[k]>views(s,key)[k] for k in views(s,key))
        print(j,s,key,(total(j,key,'blink_window')-total(s,key,'blink_window'))/mib)
ink='#1a3038'
blue='#446586'
teal='#177565'
muted='#48606a'
paper='#fbfbf8'
grid='#dce3e1'
rust='#a34e37'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'text.color':ink,
                     'axes.facecolor':paper,'figure.facecolor':paper})
def canvas(title,note,box,h=5.9):
    fig=plt.figure(figsize=(11.6,h))
    fig.text(.045,.91,title,fontsize=18,weight='bold')
    fig.text(.045,.847,note,fontsize=11,color=muted)
    ax=fig.add_axes(box)
    for spine in ax.spines.values():spine.set_visible(False)
    ax.tick_params(length=0,pad=9,labelcolor=muted)
    ax.set_axisbelow(True)
    ax.grid(axis='x',color=grid)
    return fig,ax
def finish(fig,name,caption):
    fig.text(.045,.05,caption,color=muted,fontsize=10)
    fig.savefig(out/'screenshots'/(name+'.png'),dpi=160)
    plt.close(fig)
def text(ax,x,y,s,color=ink,align='left'):
    ax.text(x,y,s,va='center',ha=align,color=color,fontsize=10.5,weight='bold')
fig,ax=canvas('Changing libc in six running Blink windows',
              'Mean RAM charged per view at Full, in MiB. Each point averages two boots with the same renderer.',
              [.184,.18,.75,.54])
apps=sorted(views(jem1),key=lambda k:views(jem1)[k]+views(jem2)[k])
for i,k in enumerate(apps):
    j,s=[statistics.mean(views(t)[k] for t in ts) for ts in zip(*pairs)]
    ax.plot([s,j],[i,i],color='#a7b6b6',lw=2.7,zorder=1)
    for x,c in [(s,teal),(j,blue)]:ax.scatter(x,i,s=100,color=c,zorder=2)
    text(ax,s-1,i,f'{s:.2f}',teal,'right')
    text(ax,j+1,i,f'{j:.2f}',blue)
    text(ax,66,i,f'{j-s:.2f}',ink,'right')
ax.set_yticks(range(len(apps)),[k[:-3].replace('_',' ').title() for k in apps])
ax.set(xticks=range(20,61,10),xlim=(17,66),ylim=(-.55,5.55))
text(ax,18,6,'Slab',teal)
text(ax,24,6,'jemalloc',blue)
text(ax,66,6,'Saved',ink,'right')
finish(fig,'allocator-views','Fleet reports each protection domain separately. Atlas and the eight JavaScript services are excluded.')
fig,ax=canvas('What changes when Tasks exits?',
              'MiB per replay. The change in the other twelve children can increase or reduce the observed drop.',
              [.198,.18,.64,.555],6.4)
entries=[]
for t,title in [('control59','Control'),('data59','V8 data'),('fine59','Fine PA'),('both59','Both'),('purge59','Pressure')]:
    r=earlier[t]
    entries.append((title,r['task_pair'],sum(r['survivor_change'].values()),r['stop']))
for t in data['order']:entries.append((t,*delta(t)))
entries.reverse()
for i,(_,pair,other,net) in enumerate(entries):
    assert net==pair-other
    a,b=pair/mib,net/mib
    color=teal if b>a else rust
    ax.plot([a,b],[i,i],color=color,lw=2)
    ax.scatter(a,i,facecolor=paper,edgecolor=ink,s=70,lw=1.6,zorder=3)
    ax.scatter(b,i,color=color,s=44,zorder=4)
    text(ax,57,i,f'{other/mib:+.2f}',color,'right')
    text(ax,60,i,f'{b:.2f}',ink,'right')
ax.set_yticks(range(len(entries)),[r[0] for r in entries])
ax.set(xlim=(39,56),xticks=range(40,57,4),ylim=(-.6,len(entries)-.4))
text(ax,39,len(entries)+.13,'Open circle = Tasks pair     Filled circle = net drop')
text(ax,57,len(entries)+.13,'Others',ink,'right')
text(ax,60,len(entries)+.13,'Net',ink,'right')
finish(fig,'allocator-stop','Net drop = Tasks window and worker at Full minus the signed growth of surviving children from Full to Held.')

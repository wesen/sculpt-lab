import {useEffect,useRef,useState} from 'react'
import {ArrowUpRight, ChartNoAxesColumn, Check, ChevronRight, Layers3, MemoryStick} from 'lucide-react'
import './allocations.css'

type Child={name:string,binary:string,epoch:number,child_id:number,used_bytes:number,used_caps:number}
type Sample={id:number,label:string,begin_us:number,end_us:number,host?:{rss:number,us:number},children:Child[]}
type Phase={kind:'pd',phase:string,pd:number,caps:number,anon:number,none:number,file:number,maps:number,unmaps:number}
type Caller={kind:'source',owner:string,phase:string,anon:number,file:number,largest:number}
type Signal={name:string,us:number,epoch:number,id:number}&(
  {kind:'window',width:number,height:number} | {kind:'pa',backing_kib:number,chunks:number} |
  {kind:'heap',frame:number,used:number,total:number,phys:number,external:number,cpp:number,committed:number,present:number} | Phase | Caller)
type Rds={component:string,allocs:number,frees:number,requested:number,net:number}
export type Evidence={samples:Sample[],signals:Signal[],rds:Rds[],requests:Mapping[]}

const fmt=new Intl.NumberFormat('en-US',{minimumFractionDigits:2, maximumFractionDigits:2})
const mib=(v:number)=>fmt.format(v/1048576)
const sec=(us:number)=>(us/1e6).toFixed(2)+' s'
const delta=(v:number)=>(v>0?'+':'')+mib(v)
const percent=(n:number,d:number)=>100*n/(d||1)+'%'
const word=(s:string)=>s==='desktop_notes'?'Desktop Notes':s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
const stages:Record<string,string>={start:'Entry',gui:'GUI',raster:'Raster',html:'HTML',platform:'Platform',document:'Document',frame1:'Frame 1',frame12:'Frame 12'}

function totals(s:Sample){
 let view=0,worker=0
 for(const c of s.children){
  if(c.binary==='blink_window')view+=c.used_bytes
  else worker+=c.used_bytes
 }
 return {...s,view,worker,total:view+worker}
}
type Pair={app:string,epoch:number,view?:Child,worker?:Child,total:number}
function grouped(c:Child[]){
 const pairs=new Map<string,Pair>()
 for(const child of c){
  const isView=child.binary==='blink_window'
  const app=isView?child.name.replace(/_ui$/,''):child.name
  const id=app+'/'+child.epoch
  const pair:Pair=pairs.get(id)??{app,epoch:child.epoch,total:0}
  pair[isView?'view':'worker']=child
  pair.total+=child.used_bytes
  pairs.set(id,pair)
 }
 return [...pairs.values()].sort((a,b)=>b.total-a.total)
}

type Mapping={name:string,epoch:number,idx:number,event_id:number,us:number,bytes:number,anonymous:number,truncated:number,site:string,note:string,chain:string[]}

function Stacks({calls,app,jump}:{calls:Mapping[],app:string,jump:(t:number)=>void}){
 const [selection,choose]=useState('')
 const [index,selectCall]=useState(0)
 const groups=new Map<string,{site:string,calls:Mapping[],bytes:number}>()
 for(const c of calls){
  const g=groups.get(c.site)??{site:c.site,calls:[],bytes:0}
  g.calls.push(c);g.bytes+=c.bytes
  groups.set(c.site,g)
 }
 const ranked=[...groups.values()].sort((a,b)=>b.bytes-a.bytes)
 const group=groups.get(selection)??ranked[0]
 const call=group.calls[index]??group.calls[0]
 return <section className="card av-stacks">
 <div className="head"><h2><Layers3/>Allocation sites · {word(app)}</h2><small>{calls.length} successful mmap requests through frame 1</small></div>
 <div className="av-traces">
 <div className="av-list">{ranked.map(g=>
 <button key={g.site} aria-pressed={group===g} onClick={()=>{choose(g.site);selectCall(0)}}>
 <span>{g.site}</span><div className="av-track"><i style={{width:percent(g.bytes,ranked[0].bytes)}}/></div>
 <small>×{g.calls.length}</small><code>{mib(g.bytes)} MiB</code></button>)}</div>
 <div className="av-chain">
 <div><b>{call.site}</b>
 {group.calls.length>1&&<select value={call.idx} aria-label="Mapping request" onChange={e=>selectCall(group.calls.findIndex(c=>c.idx===+e.target.value))}>
 {group.calls.map(c=><option key={c.idx} value={c.idx}>Call {c.idx+1} · {mib(c.bytes)} MiB</option>)}</select>}</div>
 <p>{call.note}</p>
 <small>{call.anonymous?'Anonymous':'File'} · {call.bytes.toLocaleString('en-US')} bytes · {call.truncated?'Outer frames truncated':'Captured frames'}</small>
 <ol>{call.chain.map((s,i)=><li key={i}><code>{s}</code></li>)}</ol>
 <button className="av-jump" onClick={()=>jump(call.us/1e6)}>View trace event <ArrowUpRight/></button>
 </div>
 </div>
 <div className="foot">The bars sum request sizes by site, including requests released before the first frame. The selected stack runs from the outermost captured call toward mmap.</div>
 </section>
}

function Operations({rows}:{rows:Rds[]}){
 const max=Math.max(...rows.map(r=>r.requested))
 return <section className="card"><div className="head"><h2><Layers3/>RAM dataspace events</h2><small>Recorded operations · MiB</small></div>
 <div className="scroll"><table><thead><tr><th>Component</th><th>Allocated volume</th><th>Alloc calls</th><th>Free calls</th><th>Net change</th></tr></thead>
 <tbody>{rows.map(r=><tr key={r.component}><td>{r.component}</td>
 <td><div className="av-volume"><i style={{width:percent(r.requested,max)}}/>{mib(r.requested)}</div></td>
 <td>{r.allocs}</td><td>{r.frees}</td><td>{delta(r.net)}</td></tr>)}</tbody></table></div>
 <div className="foot">Net change subtracts recorded frees. This trace has no complete inventory of live objects.</div></section>
}

const owners:Record<string,string>={pa:'PartitionAlloc',v8:'V8',base:'Chromium base',skia:'Skia',other:'Other objects'}

function Callers({signals}:{signals:Signal[]}){
 const [step,setStep]=useState('platform')
 const sources=signals.filter(x=>x.kind==='source')
 const names=[...new Set(sources.map(s=>s.phase))]
 const stage=names.includes(step)?step:names.at(-1)
 if(!stage)return null
 const rows=sources.filter(s=>s.phase===stage).sort((a,b)=>b.anon-a.anon||b.file-a.file)
 const pd=signals.find(s=>s.kind==='pd'&&s.phase===stage)
 const anon=rows.reduce((n,x)=>n+x.anon,0)
 const files=rows.reduce((n,x)=>n+x.file,0)
 const matches=pd?.kind==='pd'&&anon===pd.anon&&files===pd.file
 return <section className="card av-callers"><div className="head"><h2><ChartNoAxesColumn/>Mapping requests</h2>
 <select aria-label="Mapping checkpoint" value={stage} onChange={e=>setStep(e.target.value)}>
 {names.map(k=><option key={k} value={k}>{stages[k]}</option>)}</select></div>
 <div className="scroll"><table><thead><tr><th>Direct caller</th><th>Anon Σ</th><th>Largest anon</th><th>File Σ</th></tr></thead>
 <tbody>{rows.map(x=><tr key={x.id}><td>{owners[x.owner]}</td><td>{mib(x.anon)}</td><td>{mib(x.largest)}</td><td>{mib(x.file)}</td></tr>)}</tbody></table></div>
 <div className="foot">Cumulative MiB through {stages[stage]}. {matches?'Caller totals match the intercepted requests.':'Caller attribution incomplete.'} These are request sizes, including mappings later released.</div>
 </section>
}

function Inspector({pair,signals,jump}:{pair:Pair,signals:Signal[],jump:(t:number)=>void}){
 const win=signals.find(x=>x.kind==='window')
 const pa=signals.filter(x=>x.kind==='pa').at(-1)
 const heap=signals.filter(x=>x.kind==='heap').at(-1)
 const phases=signals.filter(x=>x.kind==='pd')
 const last=phases.at(-1)
 const peak=Math.max(...phases.map(x=>x.pd),0)
 return <section className="card av-inspect">
 <div className="head"><h2><MemoryStick/>{word(pair.app)}</h2><small>Epoch {pair.epoch}</small></div>
 <div className="av-facts">
 {[pair.view,pair.worker].map(c=>c&&<div key={c.name} title={c.used_bytes.toLocaleString('en-US')+' bytes · child '+c.child_id}>
 <code>{c.name}</code><small>{c.used_caps} caps</small><b>{mib(c.used_bytes)} MiB</b></div>)}
 </div>
 {last&&<div className="av-phases">
 <div className="av-phead"><b>Window startup</b><span>PD MiB</span><span>Δ MiB</span><span>Anon Σ</span></div>
 {phases.map((p,i)=><button key={p.id} title={'View event at '+sec(p.us)+' · '+p.maps+' maps · '+p.unmaps+' unmaps'} onClick={()=>jump(p.us/1e6)}>
 <span>{stages[p.phase]}</span><span><i style={{width:percent(p.pd,peak)}}/></span>
 <code>{mib(p.pd)}</code><code>{i?delta(p.pd-phases[i-1].pd):'—'}</code><code>{mib(p.anon)}</code>
 </button>)}
 <small>Anon Σ sums successful anonymous mmap lengths in MiB. Includes {mib(last.none)} MiB with PROT_NONE. {last.maps} maps · {last.unmaps} unmaps.</small>
 </div>}
 {pair.view?<div className="av-evidence">
 <div><b>Window measurements</b><small>Separate observations</small></div>
 {win&&<div><span>Raster payload</span><small>{win.width} × {win.height}</small><code>{mib(win.width*win.height*4)} MiB</code></div>}
 {pa&&<div><span>PA backing</span><small>{pa.chunks} chunks · {sec(pa.us)}</small><code>{mib(pa.backing_kib*1024)} MiB</code></div>}
 {heap&&<><div><span>V8 used / total</span><small>Frame {heap.frame}</small><code>{mib(heap.used)} / {mib(heap.total)} MiB</code></div>
 {heap.present===1&&<div><span>C++ GC used / committed</span><code>{mib(heap.cpp)} / {mib(heap.committed)} MiB</code></div>}</>}
 {!last&&<small>No phase counters in this recording.</small>}
 </div>:<p>This service runs without a Blink window.</p>}
 <div className="foot">Measurements can overlap. {last?'Select a startup phase to read its event.':'Only recorded signals are shown.'}</div>
 </section>
}

function History({entries,selected,choose}:{entries:ReturnType<typeof totals>[],selected:number,choose:(id:number)=>void}){
 const active=useRef<HTMLButtonElement>(null)
 useEffect(()=>{
  const ref=active.current
  const scroll=ref?.parentElement?.parentElement
  if(ref&&scroll&&scroll.scrollWidth>scroll.clientWidth){
   const box=ref.getBoundingClientRect()
   const bounds=scroll.getBoundingClientRect()
   if(box.left<bounds.left||box.right>bounds.right)scroll.scrollLeft+=box.left-bounds.left+(box.width-bounds.width)/2
  }
 },[selected])
 const ceiling=Math.max(...entries.map(s=>s.total))
 return <div className="av-scroll"><div className="av-chart">{entries.map(s=>
 <button ref={s.id===selected?active:null} key={s.id} aria-pressed={s.id===selected} aria-label={s.label+' checkpoint'} title={sec(s.end_us)+' · '+mib(s.total)+' MiB'} onClick={()=>choose(s.id)}>
 <div className="av-column"><i style={{height:percent(s.view,ceiling)}}/><i style={{height:percent(s.worker,ceiling)}}/></div>
 <span>{word(s.label).replace('Desktop Notes','Notes')}</span></button>)}</div></div>
}

export function Allocations({data,live,jump}:{data:Evidence,live:boolean,jump:(t:number)=>void}){
 const [pin,setPin]=useState<number>()
 const [app,setApp]=useState('')
 const entries=data.samples.map(totals)
 if(!entries.length)return data.rds.length?<Operations rows={data.rds}/>:<section className="card"><p>{live?'Waiting for the first Fleet report.':'No Fleet reports or RAM dataspace events in this recording.'}</p></section>
 const selected=entries.find(s=>s.id===pin)??(!live&&pin==null?entries.find(s=>s.label==='full'):undefined)??entries.at(-1)!
 const prior=entries[entries.indexOf(selected)-1]
 const pairs=grouped(selected.children)
 const pair=pairs.find(p=>p.app===app)??pairs[0]
 const signals=pair?.view?data.signals.filter(x=>x.name===pair.view!.name&&x.epoch===pair.epoch&&x.us<=selected.end_us):[]
 const maps=pair?.view?data.requests.filter(x=>x.name===pair.view!.name&&x.epoch===pair.epoch&&x.us<=selected.end_us):[]
 return <div className="av">
 <section className="card av-history">
 <div className="head"><h2><ChartNoAxesColumn/>Fleet RAM</h2>
 <div className="av-legend"><span>Windows</span><span>Workers</span>
 <button aria-pressed={pin===-1||(live&&!pin)} onClick={()=>setPin(-1)}>{(pin===-1||(live&&!pin))&&<Check/>}Latest</button></div></div>
 <div className="av-kpis">
 {[[word(selected.label)+' · '+sec(selected.end_us),mib(selected.total)],['Windows',mib(selected.view)],['Workers',mib(selected.worker)],['From previous',prior?delta(selected.total-prior.total):'—']].map(([key,v])=>
 <div key={key}><label>{key}</label><strong>{v}</strong> <em>MiB</em></div>)}
 </div>
 <History entries={entries} selected={selected.id} choose={setPin}/>
 <div className="foot"><span>{selected.children.length} children · {sec(selected.begin_us)} – {sec(selected.end_us)}</span>
 <span>Checkpoints in capture order</span>
 {selected.host&&<span>QEMU RSS {mib(selected.host.rss)} MiB at {sec(selected.host.us)}</span>}</div>
 </section>
 <div className="av-split">
 <div className="av-stack"><section className="card av-apps"><div className="head"><h2><Layers3/>Applications</h2><small>Window + worker · MiB</small></div>
 <div className="av-list">
 {pairs.map(p=><button key={p.app+p.epoch} aria-label={p.app+' allocation'} aria-pressed={p===pair} onClick={()=>setApp(p.app)}>
 <span>{word(p.app)}</span><div className="av-track"><i style={{width:percent(p.view?.used_bytes??0,pairs[0].total)}}/><i style={{width:percent(p.worker?.used_bytes??0,pairs[0].total)}}/></div>
 <code>{mib(p.total)}</code><ChevronRight/></button>)}
 </div>
 <div className="foot">Each bar combines child RAM charges from the selected report. The Atlas shell is outside Fleet.</div>
 <button className="av-jump" onClick={()=>jump(selected.end_us/1e6)}>Open event log <ArrowUpRight/></button>
 </section>
 <Callers signals={signals}/></div>
 {pair&&<Inspector pair={pair} signals={signals} jump={jump}/>}
 </div>
 {maps.length>0&&<Stacks key={pair.app+pair.epoch} calls={maps} app={pair.app} jump={jump}/>}
 {data.rds.length>0&&<Operations rows={data.rds}/>}
 </div>
}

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

type Mapping={name:string,epoch:number,idx:number,event_id:number,us:number,bytes:number,origin:string,truncated:number,site:string,note:string,chain:string[]}

type Branch={frame:string,bytes:number,n:number,cut:number,children:Map<string,Branch>}
function branch(frame:string):Branch{
 return {frame,bytes:0,n:0,cut:0,children:new Map()}
}
function tree(calls:Mapping[],label:string){
 const root=branch(label)
 for(const call of calls){
  let node=root
  for(const frame of [call.site,...call.chain]){
   node.bytes+=call.bytes;node.n++;node.cut+=call.truncated
   const next:Branch=node.children.get(frame)??branch(frame)
   node.children.set(frame,next)
   node=next
  }
  node.bytes+=call.bytes;node.n++;node.cut+=call.truncated
 }
 return root
}
const frameName=(frame:string)=>frame.split(' @ ')[0]
const frameLabel=(frame:string)=>frameName(frame).split('::').slice(-2).join('::')
const sizes=(node:Branch)=>mib(node.bytes)+' MiB · '+node.n+(node.n===1?' call':' calls')
const lane=(c:Mapping)=>c.origin.endsWith('mmap')?c.origin:'Native RAM'
export function Flame({calls,app}:{calls:Mapping[],app:string}){
 useEffect(()=>{if(window.location.hash==='#flame') document.getElementById('flame')?.scrollIntoView()},[])
 const lanes=[...new Set(calls.map(lane))].sort()
 const [filter,setFilter]=useState(lanes[0])
 const [path,zoom]=useState<string[]>([])
 const [hover,inspect]=useState<Branch>()
 const [search,find]=useState('')
 const [full,expand]=useState(false)
 const change=(next:string[])=>{zoom(next);inspect(undefined)}
 const query=search.trim().toLowerCase()
 const requests=calls.filter(c=>lane(c)===filter)
 const total=requests.reduce((sum,c)=>sum+c.bytes,0)
 const filtered=query?requests.filter(c=>[c.site,...c.chain].some(s=>s.toLowerCase().includes(query))):requests
 // Keep a compact comparison with the first single-packet measurement.
 const compact=18
 const clipped=filtered.some(c=>c.chain.length>compact)
 const root=tree(full?filtered:filtered.map(c=>({...c,chain:c.chain.slice(-compact)})),filter)
 let focus=root
 for(const name of path)focus=focus.children.get(name)??focus
 const blocks:React.ReactNode[]=[]
 let levels=0
 function draw(node:Branch,parents:string[],start:number){
  const depth=parents.length
  levels=Math.max(levels,depth+1)
  const label=node.frame+' · '+sizes(node)
  const color=query&&node.frame.toLowerCase().includes(query)?'match':/v8::|cppgc::|V8 |C\+\+ GC/.test(node.frame)?'engine':/Partition|partition_alloc/.test(node.frame)?'pool':/Font|font|FreeType|FT_|Skia|sk_|raster/.test(node.frame)?'paint':'system'
  blocks.push(<button key={blocks.length} className={depth?color:'base'} aria-label={label}
   style={{left:percent(start,focus.bytes),width:percent(node.bytes,focus.bytes),bottom:depth*23}}
   onMouseEnter={()=>inspect(node)} onFocus={()=>inspect(node)} onBlur={()=>inspect(undefined)}
   onClick={()=>change([...path,...parents])}><span>{frameLabel(node.frame)}</span></button>)
  for(const child of [...node.children.values()].sort((a,b)=>b.bytes-a.bytes)){
   draw(child,[...parents,child.frame],start)
   start+=child.bytes
  }
 }
 draw(focus,[],0)
 const detail=hover??focus
 const [name,location]=detail.frame.split(' @ ')
 return <section className="card av-flame" id="flame">
  <div className="head"><h2><Layers3/>Allocation flame graph · {word(app)}</h2>
   <div className="av-modes">{lanes.map(l=><button key={l} aria-pressed={l===filter}
    onClick={()=>{setFilter(l);find('');change([])}}>{l}</button>)}</div></div>
  <div className="av-nav">
   <input type="search" value={search} aria-label="Filter stacks" placeholder="Find a function or file" onChange={e=>{find(e.target.value);change([]);if(e.target.value)expand(true)}}/>
   {clipped&&<button aria-pressed={full} onClick={()=>{expand(!full);change([])}}>{full?'Show nearest '+compact:'Show full stacks'}</button>}
   <strong>{sizes(focus)}</strong><small>of {mib(total)} MiB · {focus.cut} depth-limited</small>
   <button disabled={!path.length} onClick={()=>change(path.slice(0,-1))}>Up one level</button>
   <button disabled={!path.length} onClick={()=>change([])}>Reset zoom</button></div>
  {!root.n?<div className="foot">No matching calls in {filter}.</div>:<>
  <div className="av-viewport" key={filter+full+path.length}>
  <div className="av-fire" style={{height:levels*23}} onMouseLeave={()=>inspect(undefined)}>{blocks}</div></div>
  <div className="av-read"><div><code>{name}</code>
  <small>{location??(detail===root?'Matching first-frame requests':root.children.has(name)?'Allocation category':'Function only · no source line recorded')}</small></div>
  <div><b>{(100*detail.bytes/(total||1)).toFixed(2)}% of {filter}</b>
  <small>{detail.bytes.toLocaleString('en-US')} bytes · {detail.n} {detail.n===1?'call':'calls'}</small></div></div>
  </>}
  <div className="foot">{clipped&&!full?'Showing the nearest '+compact+' frames per request. ':''}Read upward from category to caller to allocation. Width counts cumulative successful requests through frame 1, including released bytes. Hover or focus for source details. Click a frame to zoom. Search keeps entire matching requests. {filter==='Native RAM'?'Only pool, sparse code and private raster backing are traced.':'Mappings use Genode libc.'} Outer frames may be missing.</div>
 </section>
}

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
 <div className="head"><h2><Layers3/>Allocation sites · {word(app)}</h2><small>{calls.length} successful requests through frame 1</small></div>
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
 <small>{call.origin} · {call.bytes.toLocaleString('en-US')} bytes · {call.truncated?'Outer frames truncated':'Captured frames'}</small>
 <ol>{call.chain.map((s,i)=><li key={i}><code>{s}</code></li>)}</ol>
 <button className="av-jump" onClick={()=>jump(call.us/1e6)}>View trace event <ArrowUpRight/></button>
 </div>
 </div>
 <div className="foot">The bars sum request sizes by site, including requests released before the first frame. The selected stack runs from the outermost captured call toward the allocation.</div>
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
 const [app,setApp]=useState(()=>new URLSearchParams(window.location.search).get('app')??'')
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
 {maps.length>0&&<Flame key={'graph'+pair.app+pair.epoch} calls={maps} app={pair.app}/>}
 {maps.length>0&&<Stacks key={pair.app+pair.epoch} calls={maps} app={pair.app} jump={jump}/>}
 {data.rds.length>0&&<Operations rows={data.rds}/>}
 </div>
}

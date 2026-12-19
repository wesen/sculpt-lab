import {useState, useMemo} from 'react'
import {createRoot} from 'react-dom/client'
import {Provider} from 'react-redux'
import {configureStore} from '@reduxjs/toolkit'
import {createApi,fetchBaseQuery} from '@reduxjs/toolkit/query/react'
import {Activity,ArrowUpRight,ChevronDown,ChevronRight,Pause,Play,Search,Layers3,BarChart3,Rows3,Clock3,MemoryStick} from 'lucide-react'
import './main.css'
import {Allocations,type Evidence} from './allocations'

type Row={id:number,us:number|null,line:string,component?:string}
type Point=Record<string,number>
type Summary={restic?:number,stall?:number,name:string,seconds:number,count:number,marks:Point,host:boolean,status:string,spans:Row[],
 settings:{fleet?:boolean,cpus?:number,ram?:number,memfd?:boolean,prealloc?:boolean,early?:boolean,image?:string}}
type Lifetime={app:string,epoch:number,start_us:number,retired_us:number|null,
 worker_us:number|null,frame_us:number|null,app_us:number|null,rpc_count:number}
type Fleet={launches:Lifetime[],children:{name:string,epoch:number,used_bytes:number,used_caps:number}[],
 samples:{end_us:number}[],input:{label:string,begin_us:number,end_us:number,lower_us:number}[],
 rom:{server:string,path:string,refs:number,object:number,bytes:number}[]}
type Run=Summary & {fleet?:Fleet,series:Point[], kvm:Point[], pressure:Point[], memory:Record<string,number[]>,
 flushes:number, components:{component:string,lines:number,allocs:number,net:number|null}[],
 pauses:{seconds:number,silence_s:number,previous:string,following:string}[],errors:Row[]}
const api=createApi({baseQuery:fetchBaseQuery({baseUrl:'/api/'}),endpoints:b=>({
 runs:b.query<Summary[],void>({query:()=> 'runs'}),
 detail:b.query<Run,Pick<Summary,"name"|"status">>({query:({name})=>({url:'run',params:{name}})}),
 allocations:b.query<Evidence,Pick<Summary,"name"|"status">>({query:({name})=>({url:"allocations",params:{name}})}),
 events:b.query<Row[],Record<string,string>>({query:params=>({url:'events',params})})
})})
const store=configureStore({reducer:{[api.reducerPath]:api.reducer},middleware:g=>g().concat(api.middleware)})
const seconds=(v?:number)=>v==null?'—':v.toFixed(2)+' s'
const n=(x?:number)=>x==null?'—':Math.round(x).toLocaleString('en-US')
const memory=(r:Summary)=>r.settings.memfd?'memfd':r.settings.prealloc?'Preallocated':r.settings.ram?'Demand':'Serial'
const time=(r:Row)=>r.us==null?'—':(r.us/1e6).toFixed(3)+' s'
const title:Record<string,string>={atlas_frame:'Atlas frame',fleet_ready:'Fleet ready',relay_ready:'Relay ready',desktop_notes_ready:'Notes ready',loader:'Loader',cpu:'CPU discovery',user_space:'seL4 user space',init:'Genode init',timer:'Timer',storage_scan:'AHCI scan',browser_pd:'Web PD',browser_start:'Web started',browser_frame:'Web frame',folio_frame:'Folio frame'}
function difference(points:Point[],key:string){
 if(points.length<2||points[0][key]==null)return '—'
 return n(points.at(-1)![key]-points[0][key])
}
function phase(s:Summary){
 const p=s.spans.filter(r=>r.line.match(/^PERF span=retype .*bits=12/))
 return p.length===2?(p[1].us!-p[0].us!)/1e6:undefined
}
function rate(p:Point[],i:number,key:string){
 const a=p[i-1],b=p[i]
 if(!a||b[key]==null||a[key]==null||b[key]<a[key]||b.us<=a.us)return NaN
 return (b[key]-a[key])*1e6/(b.us-a.us)
}
function points(p:Point[],key:string,scale=1,raw=false){
 return p.map((d,i)=>[d.us/1e6,(raw?d[key]:rate(p,i,key))*scale])
}
const colors=['#436e64','#99805e','#747f9c','#a46450','#7b796c','#748373']
function laneData(run:Run){
 const logs:number[][]=[]
 run.series.forEach((pt,i)=>{if(i)logs.push([pt.us/1e6,pt.rss/2**30])})
 return [
  {name:'Guest CPU',unit:'cores',p:points(run.series,'guest_s')},
  {name:'Host kernel',unit:'cores',p:points(run.series,'system_s')},
  {name:'KVM faults',unit:'/s',p:points(run.kvm,'faults')},
  {name:'VM exits',unit:'/s',p:points(run.kvm,'exits')},
  {name:'Resident RAM',unit:'GiB',p:logs},
  {name:'Restic service',unit:'cores',p:points(run.pressure,'backup_us',1e-6)},
  {name:'CPU pressure',unit:'%',p:points(run.pressure,'cpu_us',1e-4)}
 ].filter(l=>l.p.some(p=>Number.isFinite(p[1])))
}
function Trace({run,jump}:{run:Run,jump:(at:number)=>void}){
 const [cursor,setCursor]=useState<number|null>(null)
 const lanes=useMemo(()=>laneData(run),[run])
 const end=Math.max(run.seconds,1),at=Math.min(cursor??end,end)
 const phases=run.settings.fleet ? [
  ['Boot',0,run.marks.init],['Services',run.marks.init,run.marks.atlas_frame],
  ['Desktop',run.marks.atlas_frame,end]] as const : [['Loader',0,run.marks.user_space],['Genode core',run.marks.user_space,run.marks.init],['Services',run.marks.init,run.marks.browser_start],['Web',run.marks.browser_start,run.marks.browser_frame],['After frame',run.marks.browser_frame,end]] as const
 return <section className="card chart">
  <div className="head"><h2><Activity/> Activity</h2><small>{cursor==null?'Move to inspect · click for events':seconds(at)+'   /   '+seconds(end)}</small></div>
  <div className="plot">
  <div className="lane"><label>Boot phase</label><div className="bands">{phases.map(([name,a,b])=>a!=null&&<div key={name} title={name+' · '+seconds((b??end)-a)} style={{width:(Math.max(0,(b??end)-a)/end*100)+'%'}}>{(b??end)-a>end*.1?name:''}</div>)}</div><code>{seconds(run.seconds)}</code></div>
  {lanes.map(({name,unit,p},idx)=>{
    const max=Math.max(0.001,...p.map(v=>Number.isFinite(v[1])?v[1]:0))
    const value=p.filter(v=>v[0]<=at).at(-1)?.[1]
    const line=p.map(([x,y],i)=>Number.isFinite(y)?((i&&Number.isFinite(p[i-1][1]))?'L':'M')+(x/end*1000).toFixed(2)+','+(42-y/max*37).toFixed(2):'').join('')
    return <div className="lane" key={name}><label>{name}</label>
     <svg viewBox="0 0 1000 44" preserveAspectRatio="none" style={{color:colors[idx%colors.length]}}>
     {p.map(([x,y],i)=>i&&Number.isFinite(y)&&Number.isFinite(p[i-1][1])?<polygon key={i} fill="currentColor" opacity=".13" points={[[p[i-1][0]/end*1000,43],[p[i-1][0]/end*1000,42-p[i-1][1]/max*37],[x/end*1000,42-y/max*37],[x/end*1000,43]].join(' ')}/>:null)}
     <path d={line} stroke="currentColor" strokeWidth="1.6" vectorEffect="non-scaling-stroke" fill="none"/></svg>
     <code>{value!=null&&Number.isFinite(value)?(unit==='/s'?n(value):value.toFixed(2))+' '+unit:'—'}</code></div>
  })}
  {!lanes.length&&<p className="muted">Serial recording only. Host and KVM counters were not collected.</p>}
  <div className="lane"><label>Elapsed</label><div className="ticks">{[0,.25,.5,.75,1].map(i=><span key={i}>{(end*i).toFixed(1)}s</span>)}</div></div>
  <div className="scrub" onMouseMove={e=>{const r=e.currentTarget.getBoundingClientRect();setCursor(Math.max(0,(e.clientX-r.left)/r.width*end))}} onMouseLeave={()=>setCursor(null)} onClick={e=>{const r=e.currentTarget.getBoundingClientRect();jump((e.clientX-r.left)/r.width*end)}}>
   {cursor!=null&&<i style={{left:(at/end*100)+'%'}}/>}
  </div></div>
  <div className="foot">Independent row scales · CPU in logical cores · KVM totals across vCPUs</div>
 </section>
}
const ms=(us:number|null)=>us==null?'—':n(us/1000)
function FleetPanel({data,jump}:{data:Fleet,jump:(at:number)=>void}){
 const {children,launches,input,rom,samples}=data
 const mib=(b:number)=>(b/1048576).toFixed(1)
 const total=children.reduce((sum,x)=>sum+x.used_bytes,0)
 return <section className="card context fleet">
  <div className="head"><h2><Layers3/>Fleet applications</h2><small>{samples.length?
    <>{children.length} children · {mib(total)} MiB used at {seconds(samples[0].end_us/1e6)}</>:'Awaiting init report'}</small></div>
  <div className="scroll"><table><thead><tr>{['Application','Epoch','Start · s','Worker · ms','Frame · ms','App · ms','Worker MiB','View MiB','Caps','RPCs'].map(h=><th key={h}>{h}</th>)}</tr></thead>
  <tbody>{launches.map(l=>{
   const find=(name:string)=>children.find(c=>c.name===name&&c.epoch===l.epoch)
   const worker=find(l.app),view=find(l.app+'_ui')
   return <tr key={l.app+'/'+l.epoch} className={l.retired_us==null?'':'retired'}>
    <td><button className="link" onClick={()=>jump(l.start_us/1e6)}>{l.app}<ArrowUpRight/></button>{l.retired_us!=null&&<small>retired</small>}</td>
    <td>{l.epoch}</td><td>{(l.start_us/1e6).toFixed(2)}</td><td>{ms(l.worker_us)}</td>
    <td>{ms(l.frame_us)}</td><td>{ms(l.app_us)}</td><td>{worker?mib(worker.used_bytes):'—'}</td>
    <td>{view?mib(view.used_bytes):'—'}</td><td>{worker||view?n((worker?.used_caps??0)+(view?.used_caps??0)):'—'}</td>
    <td>{n(l.rpc_count)}</td></tr>
  })}</tbody></table></div>
  <div className="foot">Times from manager start · memory from latest init report · RPCs logged by manager · select an application for events</div>
  {input.length>0&&<div className="readings"><strong>Visible response</strong>{input.map(i=>
   <button key={i.begin_us} onClick={()=>jump(i.end_us/1e6)}>{i.label} <code>{ms(i.lower_us-i.begin_us)}–{ms(i.end_us-i.begin_us)} ms</code></button>)}</div>}
  {rom.length>0&&<div className="readings"><strong>Executable ROM</strong>{rom.map(x=>
   <span key={x.server+x.object} title={x.server+' · object '+x.object}>{x.path.split('/').at(-1)} <code>{mib(x.bytes)} MiB · {x.refs} peak refs</code></span>)}</div>}
 </section>
}
function Compare({runs,select}:{runs:Summary[],select:(name:string)=>void}){
 return <section className="card"><div className="head"><h2><BarChart3/> Boot comparison</h2><small>Elapsed from process launch</small></div><div className="scroll"><table><thead><tr>{['Run','Memory','vCPU','GiB','Loader','Retype 4K','Init','Web started','First frame','Restic','CPU stall','Status'].map(t=><th key={t}>{t}</th>)}</tr></thead><tbody>
 {runs.map(r=><tr key={r.name}><td><button className="link" onClick={()=>select(r.name)}>{r.name} <ArrowUpRight/></button></td><td>{memory(r)}</td><td>{r.settings.cpus??'—'}</td><td>{r.settings.ram?r.settings.ram/1024:'—'}</td>{[r.marks.loader,phase(r),r.marks.init,r.marks.browser_start,r.marks.browser_frame].map((v,i)=><td key={i}>{seconds(v)}</td>)}<td>{r.restic==null?'—':r.restic.toFixed(2)+' cores'}</td><td>{r.stall==null?'—':r.stall.toFixed(1)+'%'}</td><td>{r.settings.early?'Init only':r.status}</td></tr>)}
 </tbody></table></div><div className="foot">Retype 4K is a duration. Other times are milestones. Restic and CPU pressure are averages over the sampled run. Missing observations appear as —.</div></section>
}
function Events({run,at,clear,poll}:{run:Run,at?:number,clear:()=>void,poll:number}){
 const [q,search]=useState(''),[pd,filter]=useState(''),[pages,page]=useState<string[]>([])
 const {currentData:rows,isError}=api.useEventsQuery({name:run.name,q,pd,before:pages.at(-1)??'',at:at?.toString()??''},{pollingInterval:pages.length||at!=null?0:poll})
 return <section className="card"><div className="head controls"><div className="search"><Search/><input aria-label="Find events" placeholder="Filter console text" value={q} onChange={e=>{search(e.target.value);page([])}}/></div>
 <select aria-label="Component" value={pd} onChange={e=>{filter(e.target.value);page([])}}><option value="">All components</option>{run.components.map(c=><option key={c.component}>{c.component}</option>)}</select>
 {at!=null&&<button onClick={()=>{clear();page([])}}>Until {seconds(at)} ×</button>}<button disabled={!pages.length} onClick={()=>page(pages.slice(0,-1))}>Newer</button>
 <button disabled={!rows||rows.length<100} onClick={()=>rows&&page([...pages,String(rows.at(-1)!.id)])}>Older</button></div>
 {isError?<p>Could not load events</p>:!rows?<p>Reading…</p>:!rows.length?<p>No matching events</p>:rows.map(r=><div className="event" key={r.id}><code>{time(r)}</code><span>{r.component||'system'}</span><code>{r.line}</code></div>)}</section>
}
const initial=new URLSearchParams(window.location.search)
function App(){
 const [tab,setTab]=useState(initial.get('view')==='allocations'?'Allocations':'Overview'),[pin,setPin]=useState(initial.get('run')??''),[paused,pause]=useState(false),[at,setAt]=useState<number>()
 const {data:runs=[],isError}=api.useRunsQuery(undefined,{pollingInterval:paused?0:1000})
 const current=runs.find(r=>r.name===pin)??runs.find(r=>r.status==='live')??runs[0]
 const poll=paused||current?.status!=='live'?0:1000
 const {currentData:r,isError:bad}=api.useDetailQuery({name:current?.name??'',status:current?.status},{skip:!current,pollingInterval:poll})
 const {currentData:evidence,isError:noEvidence}=api.useAllocationsQuery({name:current?.name??'',status:current?.status},{skip:!current||tab!=='Allocations',pollingInterval:poll})
 function select(name:string){setPin(name);if(tab!=='Allocations')setTab('Overview');setAt(undefined)}
 function jump(t:number){if(r)setPin(r.name);setAt(t+.001);setTab('Events');window.scrollTo(0,0)}
 const names=['Overview','Allocations','Compare','Events']
 return <><header><div className="wrap top"><b className="brand"><Layers3/>Sculpt <span>Observatory</span></b><nav>{names.map((t,i)=><button className={tab===t?'active':''} key={t} onClick={()=>{setTab(t);setAt(undefined)}}>{[<Activity/>,<MemoryStick/>,<BarChart3/>,<Rows3/>][i]}{t}</button>)}</nav>
 <button className="pause" onClick={()=>pause(!paused)}>{paused?<Play/>:<Pause/>}{paused?'Resume':'Pause updates'}</button></div></header>
 <main className="wrap">
 <div className="intro"><div><div className="kicker"><i/>{paused?'PAUSED':current?.status?.toUpperCase()??'WAITING'} <span> / </span> QEMU · KVM · {current?.settings.fleet?'Fleet':'Genode'}</div><h1>{tab==='Overview'?'Boot timeline':tab==='Allocations'?'Memory allocations':tab==='Events'?'Event log':'Compare runs'}</h1></div>
 {current&&tab!=='Compare'&&<div className="run"><div className="picker"><select aria-label="Run" value={pin} onChange={e=>select(e.target.value)}><option value="">Follow latest · {current.name}</option>{runs.map(s=><option key={s.name} value={s.name}>{s.name}</option>)}</select><ChevronDown/></div><small>{[current.settings.cpus&&current.settings.cpus+' vCPU',current.settings.ram&&current.settings.ram/1024+' GiB',memory(current),n(current.count)+' lines'].filter(Boolean).join('  ·  ')}</small></div>}</div>
 {isError||bad?<p>Unable to read the local recorder.</p>:tab==='Compare'?<Compare runs={runs} select={select}/>:!r?<p>Waiting for a recording…</p>:tab==='Allocations'?
  noEvidence?<p>Unable to read the allocation evidence.</p>:evidence?<Allocations key={r.name} data={evidence} live={r.status==='live'} jump={jump}/>:<p>Reading measurements…</p>
  :tab==='Events'?<Events key={r.name} run={r} poll={poll} at={at} clear={()=>setAt(undefined)}/>:<>
 <div className="stats">{(r.fleet?[['Genode init',r.marks.init],['Fleet ready',r.marks.fleet_ready],['Atlas frame',r.marks.atlas_frame],['Relay ready',r.marks.relay_ready]]:[['Genode init',r.marks.init],['4 KiB retype',phase(r)],['Web started',r.marks.browser_start],['First Web frame',r.marks.browser_frame]]).map(([key,val])=><div key={key}><label>{key}</label><strong>{typeof val==='number'?val.toFixed(2):'—'}{val!=null&&<em> s</em>}</strong></div>)}</div>
 {r.errors.length>0&&<button className="warning" onClick={()=>jump((r.errors[0].us??0)/1e6)}>{time(r.errors[0])} · {r.errors[0].line} <ChevronRight/></button>}
 {r.fleet&&<FleetPanel data={r.fleet} jump={jump}/>}
 <div className="grid"><Trace run={r} jump={jump}/><section className="card"><div className="head"><h2><Clock3/> Milestones</h2></div>
 {Object.entries(r.marks).map(([key,val])=><button key={key} className="mark" onClick={()=>jump(val)}><span>{title[key]??key}</span><code>{seconds(val)}</code></button>)}
 <div className="foot">{n(r.flushes)} mapping cache warnings</div></section></div>
 <div className="grid lower"><section className="card"><div className="head"><h2>Longest serial gaps</h2><small>Time until the next line</small></div>
 {r.pauses.slice(0,6).map(p=><button className="gap" key={p.seconds+':'+p.following} onClick={()=>jump(p.seconds)} title={p.previous+' → '+p.following}><code>{seconds(p.silence_s)}</code><span>{p.following}</span><ChevronRight/></button>)}</section>
 <section className="card"><div className="head"><h2>Components</h2><small>Latest · MiB / caps</small></div>{Object.entries(r.memory).sort((a,b)=>b[1][0]-a[1][0]).map(([name,v])=><div className="mark" key={name}><span>{name}</span><code>{(v[0]/1048576).toFixed(1)} / {n(v[1])}</code></div>)}{!Object.keys(r.memory).length&&<p>No manager samples yet.</p>}</section></div>
 {r.host&&<section className="card context"><div className="head"><h2>Host conditions</h2><small>Whole run · global counters include other processes</small></div><div className="stats">
 {([['Restic service',r.restic==null?'—':r.restic.toFixed(2)+' cores'],['CPU pressure',r.stall==null?'—':r.stall.toFixed(1)+'%'],['Compaction stalls',difference(r.series,'compact_stall')],['THP fallbacks',difference(r.series,'thp_fallback')]]).map(([label,value])=><div key={label}><label>{label}</label><strong>{value}</strong></div>)}
 </div></section>}
 <section className="card"><div className="head"><h2>Core phases</h2><small>Genode instrumentation</small></div>
 {r.spans.filter(s=>s.line.startsWith('PERF ')).map(s=><button className="gap" key={s.id} onClick={()=>jump(s.us!/1e6)}><code>{time(s)}</code><span>{s.line}</span><ChevronRight/></button>)}
 {!r.spans.some(s=>s.line.startsWith('PERF '))&&<p>No phase records in this image.</p>}</section>
 </>}
 </main></>
}
createRoot(document.getElementById('root')!).render(<Provider store={store}><App/></Provider>)

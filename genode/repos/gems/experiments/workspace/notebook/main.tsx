import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {Provider,useSelector} from 'react-redux'
import {configureStore,createSlice,type PayloadAction} from '@reduxjs/toolkit'
import {createApi,fakeBaseQuery} from '@reduxjs/toolkit/query/react'
import {BookOpen,Activity,ChevronLeft,ChevronRight,Folder,Plus,Search,Check,RotateCcw,ArrowUpRight} from 'lucide-react'

type Sample={id:number,source:'HTTP'|'Atlas',op:string,status:'ok'|'error'|'conflict',
  queueUs:number,appUs:number,storageUs?:number,httpUs?:number}
type Snapshot={recent:Sample[],totals:Record<Sample['status'],number>,depth:number,inspections:number}
function Monitor({snapshot}:{snapshot:Snapshot}){
  const {totals,recent,depth,inspections}=snapshot
  const count=totals.ok+totals.conflict+totals.error
  const peak=Math.max(1,...recent.map(e=>e.appUs))
  const ms=(value?:number)=>value===undefined?'—':(value/1000).toFixed(3)
  return <section className="monitor">
    <div className="live"><span className="signal"/> Live · sample {inspections}</div>
    <h1>Service activity</h1>
    <p>V8 application <span>→</span> SQLite records <span>·</span> durations in milliseconds</p>
    <div className="totals">
      {Object.entries({Requests:count,Accepted:totals.ok,Conflicts:totals.conflict,Errors:totals.error}).map(([name,value])=>
        <div key={name}><small>{name}</small><b>{value}</b></div>)}
    </div>
    <div className="history">
      <table><thead><tr>{['ID','Source','Action','Result','Queue','App','SQLite','HTTP'].map(k=><th key={k}>{k}</th>)}</tr></thead>
      <tbody>{recent.map(r=><tr key={r.id}>
        <td>#{r.id}</td><td>{r.source}</td><td><strong>{r.op}</strong></td>
        <td><span className={r.status}>{r.status}</span></td>
        <td>{ms(r.queueUs)}</td><td className="duration"><i style={{width:(r.appUs/peak)*100+'%'}}/>{ms(r.appUs)}</td>
        <td>{ms(r.storageUs)}</td><td>{ms(r.httpUs)}</td>
      </tr>)}</tbody></table>
    </div>
    <p>Last {depth} completions · newest first. App includes queue and storage.</p>
    <p>{local?'Open Atlas Components for RAM and capabilities. HTTP timings are available in the host view.':'HTTP measures the application round trip inside the server. A dash means no sample.'}</p>
  </section>
}

type Note={id:number,revision:number,title:string,body:string,folder:string}
type Listing={items:Omit<Note,'body'>[],total:number}
type Command=({op:'inspect'}|{op:'get',id:number}|{op:'search',q:string,offset:number}|({op:'save'|'create'}&Note))
type Response=Snapshot|Note|Listing|{error:string,current?:Note}
const local=typeof genode!=='undefined'
let deliver:((value:Response)=>void)|undefined
async function transport(command:Command):Promise<Response>{
  const body=JSON.stringify(command)
  if(local) return new Promise(resolve=>{deliver=resolve;genode.request(body)})
  return (await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body})).json()
}
// A single native session accepts one request. Polls never accumulate behind edits.
let tail=Promise.resolve(), queued=0
function send(command:Command){
  queued++
  const reply=tail.then(()=>transport(command)).catch(()=>({error:'Connection lost'}))
  tail=reply.then(()=>{queued--})
  return reply
}
const blank:Note={id:0,revision:0,title:'',body:'',folder:'Inbox'}
type Model={inspecting:boolean,snapshot?:Snapshot,draft:Note,saved:Note,conflict?:Note,dirty:boolean,busy:boolean,problem:string,
  q:string,offset:number,list:Listing,ready:boolean}
const editor=createSlice({
  name:'notebook', initialState:{inspecting:false,draft:blank,saved:blank,dirty:false,busy:false,problem:'',
    q:'',offset:0,list:{items:[],total:0},ready:false} as Model,
  reducers:{
    toggle(s){s.inspecting=!s.inspecting},
    sample(s,{payload}:PayloadAction<Snapshot>){s.snapshot=payload},
    edit(s,{payload}:PayloadAction<Partial<Note>>){
      Object.assign(s.draft,payload)
      s.dirty=['folder','body','title'].some(k=>s.draft[k as keyof Note]!==s.saved[k as keyof Note])
      s.problem=''
    },
    select(s,{payload}:PayloadAction<Note>){
      s.draft=s.saved=payload;s.dirty=false;s.conflict=undefined;s.problem=''
    },
    problem(s,{payload}:PayloadAction<string>){s.problem=payload},
    busy(s,{payload}:PayloadAction<boolean>){s.busy=payload},
    conflict(s,{payload}:PayloadAction<Note>){s.conflict=payload},
    listed(s,{payload}:PayloadAction<Listing>){s.list=payload;s.ready=true},
    query(s,{payload}:PayloadAction<{q:string,offset:number}>){Object.assign(s,payload)}
  }
})
const api=createApi({baseQuery:fakeBaseQuery<string>(),endpoints:b=>({
  write:b.mutation<Note,Note>({async queryFn(draft){
    const result=await send({...draft,op:draft.id?'save':'create'})
    if('id' in result){
      commit(actions.select(result))
      commit(actions.query({q:'',offset:0}))
      return {data:result}
    }
    if('current' in result && result.current) commit(actions.conflict(result.current))
    else commit(actions.problem('error' in result?result.error:'Save failed'))
    return {error:'unsaved'}
  }})
})})
const store=configureStore({reducer:{editor:editor.reducer,[api.reducerPath]:api.reducer},
  middleware:get=>get().concat(api.middleware)})
const actions=editor.actions
const model=()=>store.getState().editor
function commit(action:ReturnType<typeof actions[keyof typeof actions]>){
  flushSync(()=>{store.dispatch(action)})
}
async function openNote(id:number,refresh=false){
  if(model().dirty||model().busy)return
  if(!refresh)commit(actions.busy(true))
  const reply=await send({op:'get',id})
  if(!refresh)commit(actions.busy(false))
  if(refresh && (model().dirty||model().busy||model().draft.id!==id))return
  if('id' in reply){
    commit(actions.select(reply))
    if(local)genode.log('notebook opened id='+reply.id+' revision='+reply.revision)
  } else commit(actions.problem('Could not open note'))
}
let fetching=false
async function refresh(){
  if(fetching||queued||model().busy)return
  fetching=true
  const {q,offset,ready}=model()
  try{
    if(model().inspecting){
      const data=await send({op:'inspect'})
      if('recent' in data)commit(actions.sample(data))
      else commit(actions.problem('Service unavailable'))
      return
    }
    const reply=await send({op:'search',q,offset})
    const s=model()
    if(q!==s.q||offset!==s.offset)return
    if(!('items' in reply)){commit(actions.problem('Check connection or query'));return}
    if(!ready||JSON.stringify(reply)!==JSON.stringify(s.list))commit(actions.listed(reply))
    if(!ready && reply.items.length && !s.dirty)await openNote(reply.items[0].id)
    else if(s.saved.id&&!s.dirty&&!s.busy){
      const row=reply.items.find(item=>item.id===s.saved.id)
      if(!row||row.revision>s.saved.revision)await openNote(s.saved.id,true)
    }
  }finally{fetching=false}
}
function tick(){void refresh()}
if(local)genode.onstate=(topic,text)=>{
  if(topic==='tick')tick()
  else if(topic==='state'){
    const receive=deliver;deliver=undefined
    receive?.(JSON.parse(text))
  }
}
else setInterval(tick,1000)
function App(){
  const s=useSelector((root:ReturnType<typeof store.getState>)=>root.editor)
  const {draft:d,list,q,offset,busy,dirty,conflict}=s
  const [write]=api.useWriteMutation()
  const edit=(p:Partial<Note>)=>store.dispatch(actions.edit(p))
  const query=(q:string,offset=0)=>{store.dispatch(actions.query({q,offset}));tick()}
  const bytes=(v:string)=>new TextEncoder().encode(JSON.stringify(v)).length-2
  const full=bytes(d.body)>2048||bytes(d.title)>128||bytes(d.folder)>64
  async function save(){
    commit(actions.busy(true))
    await write(d)
    commit(actions.busy(false))
    tick()
  }
  return <main>
    <header><BookOpen size={23}/><b>Notebook</b><span className="location">{local?'Atlas':'Web'}</span>
      <button className="inspect" onClick={()=>{commit(actions.toggle());tick()}}><Activity/>{s.inspecting?'Editor':'Activity'}</button>
      {!s.inspecting&&<button className="new" disabled={busy||dirty} onClick={()=>commit(actions.select(blank))}><Plus/>New note</button>}
    </header>
    {s.inspecting?(s.snapshot?<Monitor snapshot={s.snapshot}/>:<p>{s.problem||'Sampling…'}</p>):<>
    <aside>
      <label className="search"><Search/><input aria-label="Search" placeholder="Search notes" maxLength={128}
        value={q} onChange={e=>query(e.target.value)}/></label>
      <div className="label">{q?'Results':'All notes'} <span>{list.total}</span></div>
      <nav>{list.items.map(n=><button key={n.id} aria-current={n.id===d.id} disabled={busy||dirty}
        onClick={()=>openNote(n.id)}><strong>{n.title}</strong><small>{n.folder} · r{n.revision}</small></button>)}
        {!list.items.length&&<p>{!s.ready?'Connecting…':q?'No matches':'Your notes will appear here.'}</p>}</nav>
      {list.total>8&&<div className="pages"><button aria-label="Previous" disabled={!offset} onClick={()=>query(q,offset-8)}><ChevronLeft/></button>
        {offset+1}–{offset+list.items.length}<button aria-label="Next" disabled={offset+8>=list.total} onClick={()=>query(q,offset+8)}><ChevronRight/></button></div>}
    </aside>
    <article>
      <div className="bar"><Folder/><input aria-label="Folder" disabled={busy} value={d.folder} placeholder="Folder" onChange={e=>edit({folder:e.target.value})}/>
        <span>{d.id?'Revision '+d.revision:'New note'}</span></div>
      <input className="title" aria-label="Title" disabled={busy} value={d.title} placeholder="Untitled" onChange={e=>edit({title:e.target.value})}/>
      <textarea aria-label="Body" spellCheck={false} disabled={busy} value={d.body} placeholder="Start writing…"
        onChange={e=>edit({body:e.target.value})}/>
      {conflict&&<div role="alert">Revision {conflict.revision} was saved elsewhere. Your draft is still here.
        <button onClick={()=>commit(actions.select(conflict))}>Load saved revision <ArrowUpRight/></button></div>}
      <footer><span role="status">{s.problem||(!s.ready?'Connecting':busy?'Working…':full?'Over size limit':conflict?'Conflict':dirty?'Unsaved changes':d.id?'Saved':'Ready')}</span>
        {dirty&&!conflict&&<button disabled={busy} onClick={()=>commit(actions.select(s.saved))}><RotateCcw/>Discard</button>}
        <button className="save" disabled={busy||!dirty||full||!!conflict||!d.title.trim()||!d.folder.trim()||!s.ready}
          onClick={save}><Check/>Save</button></footer>
    </article></>}
  </main>
}
flushSync(()=>createRoot(document.querySelector('#folio')!).render(<Provider store={store}><App/></Provider>))
tick()

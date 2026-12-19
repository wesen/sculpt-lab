import {createRoot} from 'react-dom/client'
import React,{useMemo} from 'react'
import {flushSync} from 'react-dom'
import {Provider,useSelector} from 'react-redux'
import {configureStore,createSlice,type PayloadAction} from '@reduxjs/toolkit'
import {createApi,fakeBaseQuery} from '@reduxjs/toolkit/query/react'
import {Layers} from 'lucide-react'
type Snapshot={independent?:boolean,choices:{id:string,title:string}[],instance:number,generation:number,title:string,id:string,version:number,
  state:unknown,view:string,html:string,css:string}
type Reply=Snapshot|{error:string}
const local=typeof genode!=='undefined'
let receive:((r:Reply)=>void)|undefined
async function request(data:object):Promise<Reply>{
  const body=JSON.stringify(data)
  if(local)return new Promise(resolve=>{receive=resolve;genode.request(body)})
  return (await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body})).json()
}
const session=createSlice({name:'session',initialState:{snapshot:undefined as Snapshot|undefined,error:'',busy:false},
  reducers:{
    update(s,{payload}:PayloadAction<Reply>){
      if('error' in payload)s.error=payload.error
      else {s.snapshot=payload;s.error=''}
    },
    pending(s,{payload}:PayloadAction<boolean>){s.busy=payload}
  }})
let running=false,again=false
let queued:{command:object,resolve:(ok:boolean)=>void}|undefined
async function exchange(command?:object):Promise<boolean>{
  if(running){
    if(!command){again=true;return false}
    // A notification can start a read between rendering and the next click.
    // Keep one command with its original instance, ahead of the next refresh.
    if(queued||store.getState().session.busy)return false
    flushSync(()=>{store.dispatch(session.actions.pending(true))})
    return new Promise(resolve=>{queued={command,resolve}})
  }
  running=true
  if(command)flushSync(()=>{store.dispatch(session.actions.pending(true))})
  try{
    const result=await request(command||{op:'read'}).catch(()=>({error:'Connection lost'}))
    flushSync(()=>{store.dispatch(session.actions.update(result))})
    if(local&&'instance' in result)genode.log('Studio view '+result.id+' instance='+result.instance+' version='+result.version+' generation='+result.generation)
    return !('error' in result)
  }finally{
    running=false
    if(command)flushSync(()=>{store.dispatch(session.actions.pending(false))})
    if(queued){
      const next=queued
      queued=undefined
      void exchange(next.command).then(next.resolve)
    }else if(again){again=false;void exchange()}
  }
}
const api=createApi({baseQuery:fakeBaseQuery<string>(),endpoints:b=>({
  action:b.mutation<boolean,object>({async queryFn(command){return {data:await exchange(command)}}})
})})
const store=configureStore({reducer:{session:session.reducer,[api.reducerPath]:api.reducer},
  middleware:get=>get().concat(api.middleware)})
function Studio(){
  const {snapshot:s,busy,error}=useSelector((r:ReturnType<typeof store.getState>)=>r.session)
  const [run]=api.useActionMutation()
  const View=useMemo(()=>s?new Function('React',s.view)(React):null,[s?.view])
  const act=(method:string,args?:object)=>run({op:'act',method,args,instance:s?.instance}).unwrap()
  return <main>
    <header><Layers size={23}/>Studio<i/>{s?.independent?<b>{s.title}</b>:s&&<>
      <select aria-label="Application" value={s.id} disabled={busy}
        onChange={e=>run({op:'launch',id:e.target.value,instance:s.instance})}>
        {s.choices.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}
      </select>
      <button className="restart" disabled={busy} onClick={()=>run({op:'restart',instance:s.instance})}>Restart</button>
    </>}<small>{local?'Atlas':'Web'}</small></header>
    {error&&<p role="alert">{error}</p>}
    {s&&<article>
      <style>{s.css}</style>
      <div className="crumb" dangerouslySetInnerHTML={{__html:s.html}}/>
      <View key={s.instance} state={s.state} act={act} busy={busy} refresh={exchange}/>
    </article>}
    <footer>{s?<><span>● Connected</span>{s.id} · v{s.version} · instance {s.instance} · change {s.generation}</>:'Connecting…'}</footer>
  </main>
}
flushSync(()=>createRoot(document.getElementById('studio')!).render(<Provider store={store}><Studio/></Provider>))
if(local)genode.onstate=(topic,text)=>{
  if(topic==='state'){const fn=receive;receive=undefined;fn?.(JSON.parse(text))}
  if(topic==='changed')void exchange()
}
else {
  const stream=new EventSource('/events')
  stream.onmessage=()=>void exchange()
}

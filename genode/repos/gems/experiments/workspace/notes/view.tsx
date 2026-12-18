import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {Provider,useSelector} from 'react-redux'
import {configureStore,createSlice,type PayloadAction} from '@reduxjs/toolkit'
import {createApi,fakeBaseQuery} from '@reduxjs/toolkit/query/react'
import {Check, Circle, HardDrive, NotebookPen, RotateCcw, Save} from 'lucide-react'
import {command,fits,room,state,type State} from './model'

const generation=Array.from(crypto.getRandomValues(new Uint8Array(16)),
  b=>b.toString(16).padStart(2,'0')).join('')
type Editor={saved?:State,draft:string,warning:string,saving:boolean}
const editor=createSlice({
  name:'editor',initialState:{draft:'',warning:'',saving:false} as Editor,
  reducers:{
    receive(e,{payload:s}:PayloadAction<State>) {
      if (!e.saved || (!e.saving && e.draft===e.saved.body)) e.draft=s.body
      e.saved=s
    },
    edit(e,{payload}:PayloadAction<string>) {e.draft=payload},
    reload(e) {if(e.saved) e.draft=e.saved.body; e.warning=''},
    begin(e) {e.saving=true; e.warning=''},
    finish(e,{payload}:PayloadAction<string>) {e.saving=false; e.warning=payload}
  }
})
type Result={data:number}|{error:string}
let seq=0
let pending:undefined|{seq:number,resolve:(r:Result)=>void}
function submit({s,body}:{s:State,body:string}) {
  return new Promise<Result>(resolve=>{
    if(pending || s.writer!==generation) return resolve({error:'Waiting for the service'})
    const bytes=JSON.stringify(command(s,++seq,body))
    if(!room(body)||!fits(bytes)) return resolve({error:'Shorten this note to save it.'})
    store.dispatch(begin())
    pending={seq,resolve}
    genode.request(bytes)
  })
}
const api=createApi({baseQuery:fakeBaseQuery<string>(),endpoints:b=>({
  save:b.mutation<number,{s:State,body:string}>({queryFn:submit})
})})
const store=configureStore({reducer:{editor:editor.reducer,[api.reducerPath]:api.reducer},
  middleware:get=>get().concat(api.middleware)})
const {receive,edit,reload,begin,finish}=editor.actions
let boot=''
genode.onstate=(topic,text)=>{
  if(topic!=='state') return
  let s:State
  try { s=state(text) } catch { return }
  const restart=s.boot!==boot
  if(!restart && s.writer!==generation) return
  if(!restart && s.revision<(store.getState().editor.saved?.revision??0)) return
  boot=s.boot
  flushSync(()=>{
    store.dispatch(receive(s))
    if(!pending) return
    const match=(ack:State['ack']|undefined)=>ack?.generation===generation && ack.seq===pending?.seq
    const saved=match(s.ack)
    if(!saved && !restart && !match(s.rejection)) return
    const message=saved?'':restart?'Service restarted. Review and save your draft again.':
      s.rejection?.error==='conflict'?'The note changed. Reload or save over this revision.':'Shorten this note to save it.'
    store.dispatch(finish(message))
    pending.resolve(saved?{data:s.revision}:{error:message})
    pending=undefined
  })
  if(restart) genode.request(JSON.stringify({action:'attach',boot,generation}))
  else genode.log('notes view revision='+s.revision+' seq='+(s.ack?.seq??0))
}
function App(){
  const {draft,saved,warning,saving:isLoading}=useSelector((s:ReturnType<typeof store.getState>)=>s.editor)
  const [save]=api.useSaveMutation()
  const ready=saved?.writer===generation
  const dirty=draft!==saved?.body
  const full=!room(draft)
  const words=draft.trim().split(/\s+/u).filter(Boolean).length
  const status=!ready?'Connecting':isLoading?'Saving…':full?'Note too long':dirty?'Unsaved changes':'Saved'
  return <main>
    <header><span className="mark"><NotebookPen/></span><b>Notes</b>
      <div className="actions">
        <button disabled={!ready||!dirty||isLoading} onClick={()=>store.dispatch(reload())}><RotateCcw/>Reload</button>
        <button className="primary" disabled={!ready||!dirty||full||isLoading}
          onClick={()=>{if(saved) save({s:saved,body:draft})}}><Save/>Save</button>
      </div>
    </header>
    <section>
      <div className="meta"><span>LOCAL NOTE</span><i/>REV. {String(saved?.revision??0).padStart(2,'0')}</div>
      <textarea aria-label="Note" disabled={!ready} placeholder="Start writing…" spellCheck={false}
        value={draft} onChange={e=>store.dispatch(edit(e.target.value))}/>
      {(warning||full)&&<p role="alert">{full?'Shorten this note to save it.':warning}</p>}
    </section>
    <footer><span role="status">{ready&&!dirty?<Check/>:<Circle/>}{status}</span>
      <span>{words} {words===1?'word':'words'}</span><span className="volume"><HardDrive/>Private storage</span></footer>
  </main>
}
const root=createRoot(document.getElementById('notes')!)
flushSync(()=>root.render(<Provider store={store}><App/></Provider>))
genode.log('notes mounted')

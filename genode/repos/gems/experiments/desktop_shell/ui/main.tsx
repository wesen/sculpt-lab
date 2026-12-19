import React from 'react'
import {Components, initialInspector, matches, type Inspector, type Child} from './components'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {configureStore, createSlice, type PayloadAction} from '@reduxjs/toolkit'
import {AppWindow, ArrowUpRight, Check, ChevronDown, Globe2, LayoutGrid, LibraryBig, ListChecks, Minus, NotebookPen, PencilLine, Search, Tally5, X, Columns2, Network} from 'lucide-react'

declare const STUDIO: boolean
declare const genode: {
  publish(scene:string): void
  request(action:string): void
  log(message:string): void
  onstate(topic:string, text:string): void
}

const apps = {
  web: {name:'Web', desc:'Browse the web', Icon:Globe2, x:30, y:47},
  folio: {name:'Folio', desc:'Library and notes', Icon:LibraryBig, x:1086, y:47},
  notes: {name:typeof STUDIO!=='undefined'&&STUDIO?'Studio':'Notes', desc:typeof STUDIO!=='undefined'&&STUDIO?'JavaScript applications':'Write a local document', Icon:NotebookPen, x:560, y:140},
  pad: {name:'Sketch', desc:'Draw on a resizable canvas', Icon:PencilLine, x:630, y:250}
}
type Entry = {id:number, app:keyof typeof apps | `fleet/${string}`, w:number, h:number}
type Win = Entry & {x:number, y:number, hidden:boolean, slot?:number}
function info({app,w,h,slot=0}:Entry & {slot?:number}) {
  if(app in apps) return apps[app as keyof typeof apps]
  const id=app.slice('fleet/'.length)
  const name=id[0].toUpperCase()+id.slice(1).replaceAll('_',' ')
  const Icon=id==='tasks'?ListChecks:id==='tally'?Tally5:AppWindow
  // Two columns separated by a header inset on each side of the midline.
  // Cascade subsequent rows by one title bar, keeping controls on screen.
  const x=slot%2===0 ? innerWidth/2-12-w : innerWidth/2+12
  const y=(innerHeight-h-34)/2 + 34*Math.floor(slot/2)
  return {name,Icon,desc:'Studio · '+id,
    x:Math.max(0,Math.min(x,innerWidth-w)),y:Math.max(42,Math.min(y,innerHeight-34))}
}
type Snapshot = {serial:number, windows:Entry[],activate?:number}
type State = {serial:number, stack:Win[], menu:boolean, query:string, inspector?:Inspector}
const initial:State = {serial:0, stack:[], menu:false, query:''}
const desktop = createSlice({
  name:'desktop', initialState:initial,
  reducers:{
    inspect(state,{payload}:PayloadAction<Partial<Inspector>|null>) {
      state.inspector=payload?{...(state.inspector ?? initialInspector),...payload}:undefined
      state.menu=false
    },
    registry(state, {payload}:PayloadAction<Snapshot>) {
      state.serial=payload.serial
      const byId=new Map(payload.windows.map(w=>[w.id,w]))
      state.stack=state.stack.filter(w=>byId.has(w.id))
      for (const w of state.stack) Object.assign(w,byId.get(w.id))
      for(const e of payload.windows) if(!state.stack.some(w=>w.id===e.id)) {
        // A restarting component has a new WM handle. Reuse the vacant
        // position without moving other running applications.
        let slot:number|undefined
        if(e.app.startsWith('fleet/')){
          slot=0
          while(state.stack.some(w=>w.slot===slot))slot++
        }
        const {x,y}=info({...e,slot})
        state.stack.push({...e,x,y,slot,hidden:e.app==='pad'})
      }
    },
    activate(state,{payload:id}:PayloadAction<number>) {
      state.menu=false
      const i=state.stack.findIndex(w=>w.id===id)
      if(i>=0) {
        const w=state.stack.splice(i,1)[0]
        w.hidden=false
        state.stack.push(w)
      }
    },
    hide(state,{payload:id}:PayloadAction<number>) {
      const win=state.stack.find(w=>w.id===id)
      if(win) win.hidden=true
    },
    arrange(state) {
      for(const w of state.stack) {
        const {x,y}=info(w)
        w.x=x; w.y=y
        w.hidden=w.app==='pad'
      }
      state.menu=false
    },
    menu(state,{payload}:PayloadAction<boolean>) {
      state.menu=payload
      state.query=''
    },
    query(state,{payload}:PayloadAction<string>) { state.query=payload },
    move(state,{payload:p}:PayloadAction<{id:number,x:number,y:number}>) {
      const w=state.stack.find(w=>w.id===p.id)
      if(w) {w.x=p.x;w.y=p.y}
    }
  }
})
const store=configureStore({reducer:desktop.reducer})
const action=desktop.actions
const root=createRoot(document.getElementById('folio')!)
let drag:{id:number,dx:number,dy:number,resize:boolean}|undefined
let outline:{x:number,y:number,w:number,h:number}|undefined
const active=(s:State)=>s.stack.findLast(w=>!w.hidden)?.id || 0
const available=(s:State)=>s.stack.filter(w=>info(w).name.toLowerCase().includes(s.query.toLowerCase()))
const send=(id:number,w:number,h:number)=>genode.request(
  'request | serial: '+store.getState().serial+' | id: '+id+' | width: '+w+' | height: '+h+'\n-\n')
function apply(a:ReturnType<(typeof action)[keyof typeof action]>) {
  store.dispatch(a)
  render()
}
function inspect(patch:Partial<Inspector>|null) {
  const wasOpen=!!store.getState().inspector
  if(!!patch!==wasOpen) genode.request('inspect | open: '+(patch?'yes':'no')+'\n-\n')
  apply(action.inspect(patch))
}
function render() {
  const state=store.getState()
  if(drag && !state.stack.some(w=>w.id===drag!.id)) {drag=undefined;outline=undefined}
  flushSync(()=>root.render(<Desktop state={state}/>))
  // DOM order is paint order. Each shell slice reads the same screen-sized buffer.
  let text='scene | serial: '+state.serial+' | focus: '+(state.menu||state.inspector?0:active(state))+'\n'
  for(const el of document.querySelectorAll<HTMLElement>('[data-layer]')) {
    const r=el.getBoundingClientRect()
    if(!r.width || !r.height) continue
    text+='+ layer | id: '+el.dataset.layer+' | x: '+Math.round(r.x)+' | y: '+Math.round(r.y)
      +' | w: '+Math.round(r.width)+' | h: '+Math.round(r.height)+'\n'
  }
  genode.publish(text+'-\n')
}
function start(e:React.MouseEvent,w:Win,resize=false) {
  e.preventDefault()
  drag={id:w.id,resize,dx:e.clientX-w.x,dy:e.clientY-w.y}
  apply(action.activate(w.id))
}
window.addEventListener('mousemove',e=>{
  if(!drag) return
  const win=store.getState().stack.find(w=>w.id===drag!.id)
  if(!win) return
  if(drag.resize) {
    outline={x:win.x,y:win.y+34,w:Math.min(innerWidth,Math.max(240,e.clientX-win.x)),
             h:Math.min(innerHeight-80,Math.max(120,e.clientY-win.y-34))}
    render()
  } else {
    // Leave the title and its controls reachable at either screen edge.
    const x=Math.min(innerWidth-140, Math.max(140-win.w, e.clientX-drag.dx))
    const y=Math.min(innerHeight-34,Math.max(42,e.clientY-drag.dy))
    apply(action.move({id:win.id,x,y}))
  }
})
window.addEventListener('mouseup',()=>{
  if(!drag) return
  if(outline) send(drag.id,outline.w,outline.h)
  genode.log('drop '+drag.id)
  outline=undefined;drag=undefined
  render()
})
window.addEventListener('keydown',e=>{
  const state=store.getState()
  const panel=state.inspector
  if(panel) {
    e.preventDefault()
    if(e.key==='Escape') inspect(null)
    else if(e.key==='Enter') {
      const first=matches(panel)[0]
      if(first) inspect({selected:first.name,providers:0,clients:0})
    } else if(e.key==='Backspace') inspect({search:panel.search.slice(0,-1),index:0})
    else if(e.key.length===1 && !e.ctrlKey && !e.altKey) inspect({search:panel.search+e.key,index:0})
    return
  }
  if(e.key==='Escape') { drag=undefined;outline=undefined;apply(action.menu(false));return }
  if(!state.menu) return
  e.preventDefault()
  if(e.key==='Enter') {
    const first=available(state)[0]
    if(first) apply(action.activate(first.id))
  } else if(e.key==='Backspace') apply(action.query(state.query.slice(0,-1)))
  else if(e.key.length===1 && !e.ctrlKey && !e.altKey) apply(action.query(state.query+e.key))
})
function Desktop({state:s}:{state:State}) {
  const current=active(s)
  const tasks=[...s.stack].sort((a,b)=>info(a).x-info(b).x)
  return <main onMouseDown={e=>{if(e.target===e.currentTarget) apply(action.menu(false))}}>
    <div className="wall"><LayoutGrid/><b>Atlas</b><span>Genode desktop</span></div>
    {s.stack.map(w=>{
      if(w.hidden) return null
      const {Icon,name}=info(w)
      return <article key={w.id} style={{left:w.x,top:w.y,width:w.w}} className={current===w.id?'front':''}>
        <header data-layer="0" onMouseDown={e=>start(e,w)} onDoubleClick={()=>apply(action.arrange())}>
          <Icon/><b>{name}</b>
          <span className="geometry">{w.w} × {w.h}</span>
          <button aria-label={'Minimize '+name} onMouseDown={e=>e.stopPropagation()} onClick={()=>apply(action.hide(w.id))}><Minus/></button>
          {w.slot===undefined && w.app!=='folio' && <button aria-label={'Close '+name} onMouseDown={e=>e.stopPropagation()} onClick={()=>send(w.id,0,0)}><X/></button>}
        </header>
        <section style={{height:w.h}} data-layer={w.id} onMouseDown={()=>apply(action.activate(w.id))}/>
        <i className="line" data-layer="0"/>
        {w.app==='pad' && <button data-layer="0" aria-label="Resize Sketch" className="grip" onMouseDown={e=>start(e,w,true)}/>}
      </article>
    })}
    {outline && <div className="outline" style={{left:outline.x,top:outline.y,width:outline.w,height:outline.h}}>
      {['top','right','bottom','left'].map(edge=><i data-layer="0" key={edge} className={edge}/>)}
    </div>}
    {s.inspector && <Components state={s.inspector} change={inspect} close={()=>inspect(null)}/>}
    <nav data-layer="0">
      <button className="home" aria-label="Applications" onClick={()=>{if(s.inspector) inspect(null);apply(action.menu(!s.menu))}}><LayoutGrid/> Atlas <ChevronDown/></button>
      <div className="tasks">{tasks.map(w=>{
        const {Icon,name}=info(w)
        return <button key={w.id} className={w.hidden?'idle':w.id===current?'selected':''}
          onClick={()=>{if(s.inspector) inspect(null);apply(!w.hidden && current===w.id && !s.menu && !s.inspector?action.hide(w.id):action.activate(w.id))}}>
          <Icon/>{name}<i/>
        </button>
      })}</div>
      <button className={s.inspector?'selected':'tile'} onClick={()=>inspect(s.inspector?null:{})}><Network/> Components</button>
      <button className="tile" onClick={()=>{if(s.inspector) inspect(null);apply(action.arrange())}}><Columns2/>Arrange</button>
      <span className="status"><i/> {tasks.length} running</span>
    </nav>
    {s.menu && <aside data-layer="0">
      <div className="search"><Search/>{s.query || 'Find an application'}<kbd>Esc</kbd></div>
      <small>Applications</small>
      {available(s).map(w=>{
        const {Icon,name,desc}=info(w)
        return <button key={w.id} onClick={()=>apply(action.activate(w.id))}>
          <Icon/><span><b>{name}</b>{desc}</span>{w.id===current?<Check/>:<ArrowUpRight/>}
        </button>
      })}
      {!available(s).length && <p>No matching applications</p>}
    </aside>}
  </main>
}
genode.onstate=(topic,text)=>{
  if(topic==='components' && store.getState().inspector) {
    const children:Child[]=JSON.parse(text)
    children.sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0)
    inspect({children})
  }
  if(topic==='menu') {
    if(store.getState().inspector) inspect(null)
    apply(action.menu(!store.getState().menu))
  }
  if(topic==='windows') {
    const snapshot:Snapshot=JSON.parse(text)
    store.dispatch(action.registry(snapshot))
    if(store.getState().stack.some(w=>!w.hidden && w.id===snapshot.activate))
      store.dispatch(action.activate(snapshot.activate!))
    render()
  }
}
genode.log('Atlas ready')

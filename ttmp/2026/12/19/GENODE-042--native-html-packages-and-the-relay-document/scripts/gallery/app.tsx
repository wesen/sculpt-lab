import React, {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Provider} from 'react-redux'
import {configureStore} from '@reduxjs/toolkit'
import {createApi,fetchBaseQuery} from '@reduxjs/toolkit/query/react'
import {ArrowLeft,ArrowRight,ChevronDown,Copy,FileText,Image as Photo,Layers,Maximize2,Minimize2,Pause,Play,Search,ZoomIn,ZoomOut} from 'lucide-react'
import './app.css'

type Kind='image'|'doc'
type Item={id:string,kind:Kind,file:string,ticket:string,project:string,title:string,modified:number,bytes:number}
const api=createApi({
  baseQuery:fetchBaseQuery({baseUrl:'/'}),
  endpoints:b=>({
    revision:b.query<string,void>({query:()=> 'revision'}),
    catalog:b.query<Item[],string>({query:()=> 'index',keepUnusedDataFor:0}),
    doc:b.query<string,string>({query:key=>({url:'doc/'+key,responseHandler:'text'})}),
  })
})
const store=configureStore({reducer:{[api.reducerPath]:api.reducer},middleware:g=>g().concat(api.middleware)})
const date=(item:Item)=>new Date(item.modified)
const day=(item:Item)=>date(item).toLocaleDateString('en-US',{month:'short',day:'numeric'})
const time=(item:Item)=>date(item).toLocaleTimeString('en-GB',{hour12:false})
const source=(item:Item,type:string)=>'/'+type+'/'+item.id+'?v='+item.modified
const title=(item:Item)=>item.title.replace(/^(?:GENODE-\d+\s*[-—:]?\s*)/i,'')
const readHash=()=>location.hash.slice(1).split('/')
function Reader({item,anchor}:{item:Item,anchor?:string}){
  const result=api.useDocQuery(item.id+'?v='+item.modified)
  const body=result.currentData
  useEffect(()=>{
    if(body&&anchor)document.getElementById(anchor)?.scrollIntoView()
  },[body,anchor])
  if(!body)return <p>{result.isError?'Document unavailable':'Rendering…'}</p>
  return <article dangerouslySetInnerHTML={{__html:body}}/>
}

function App(){
  const revision=api.useRevisionQuery(undefined,{pollingInterval:2000})
  const {data:items=[]}=api.useCatalogQuery(revision.data||'',{skip:!revision.data})
  const [kind,setKind]=useState<Kind>('image')
  const [hash,changeHash]=useState(readHash)
  const [query,setQuery]=useState('')
  const [ticket,setTicket]=useState('')
  const [focus,setFocus]=useState(false)
  const [zoom,setZoom]=useState(false)
  const [limit,setLimit]=useState(48)
  const [copied,setCopied]=useState(false)
  const pinned=items.find(i=>i.id===hash[0])
  const all=items.filter(i=>i.kind===kind)
  const terms=query.trim().toLowerCase().split(/\s+/)
  const results=all.filter(i=>(!ticket||ticket===i.ticket)&&terms.every(t=>
    (i.ticket+' '+i.title+' '+i.project+' '+i.file).toLowerCase().includes(t)))
  const current=results.find(i=>i.id===hash[0])||results[0]
  const position=current?results.indexOf(current):-1
  const tickets=[...new Set(all.map(i=>i.ticket))].sort().reverse()
  const following=!hash[0]&&kind==='image'

  function select(id=''){
    history.replaceState(null,'',id?'#'+id:location.pathname)
    changeHash(readHash())
    setZoom(false)
  }
  function tab(k:Kind){setKind(k);select();setQuery('');setLimit(48)}
  function go(delta:number){
    if(results[position+delta]) select(results[position+delta].id)
  }
  useEffect(()=>{
    const link=()=>{changeHash(readHash());setQuery('');setTicket('');setZoom(false)}
    addEventListener('hashchange',link)
    return ()=>removeEventListener('hashchange',link)
  },[])
  useEffect(()=>{if(pinned)setKind(pinned.kind)},[pinned?.id])
  // Reading a document should remain stable when another ticket is updated.
  useEffect(()=>{if(!hash[0]&&kind==='doc'&&current)select(current.id)},[kind,current?.id,hash[0]])
  useEffect(()=>{
    if(position>=limit)setLimit(position+48)
    if(position>=0)document.querySelector('.selected')?.scrollIntoView({block:'nearest'})
    setZoom(false)
  },[current?.id,position])
  useEffect(()=>{
    const press=(e:KeyboardEvent)=>{
      if(e.key==='Escape'){setFocus(false);setZoom(false);return}
      if(e.target instanceof HTMLInputElement||e.target instanceof HTMLSelectElement)return
      if(e.key==='ArrowLeft')go(-1)
      if(e.key==='ArrowRight')go(1)
      if(e.key==='/'&&!e.metaKey&&!e.ctrlKey){e.preventDefault();document.querySelector('input')?.focus()}
    }
    addEventListener('keydown',press)
    return ()=>removeEventListener('keydown',press)
  })
  const online=!revision.isError
  async function share(){
    if(!current)return
    await navigator.clipboard.writeText(location.origin+location.pathname+'#'+current.id)
    setCopied(true)
    setTimeout(()=>setCopied(false),1400)
  }
  return <div id="app" className={focus?'focus':''}>
    <header><div className="brand"><span><Layers/></span>Sculpt Lab <small>Archive</small></div>
    <nav>{(['image','doc'] as const).map(k=><button key={k} className={kind===k?'active':''} onClick={()=>tab(k)}>
      {k==='image'?<Photo/>:<FileText/>}{k==='image'?'Screenshots':'Documents'}
      <b>{items.filter(i=>i.kind===k).length.toLocaleString()}</b>
    </button>)}</nav>
    <div className={'connection '+(online?'':'down')}><i/>{online?'Live updates':'Reconnecting'}</div></header>
    <aside>
      <div className="filters">
        <label><Search/><input type="search" placeholder="Search titles, files, tickets…" value={query}
          onChange={e=>{setQuery(e.target.value);select();setLimit(48)}}/></label>
        <label><Layers/><select value={ticket} aria-label="Ticket" onChange={e=>{setTicket(e.target.value);select();setLimit(48)}}>
          <option value="">All tickets</option>{tickets.map(t=><option key={t}>{t}</option>)}</select><ChevronDown/></label>
      </div>
      <div className="meta"><span>Newest first</span>{results.length.toLocaleString()} {kind==='image'?'capture':'document'}{results.length===1?'':'s'}</div>
      <div className="list" key={kind+ticket+query} onScroll={e=>{
        const el=e.currentTarget
        if(el.scrollHeight-el.scrollTop-el.clientHeight<el.clientHeight)setLimit(n=>Math.min(n+48,results.length))
      }}>
        {results.slice(0,limit).map(item=><button key={item.id} className={'item '+(current===item?'selected':'')} onClick={()=>select(item.id)}>
          {item.kind==='image'?<img loading="lazy" src={source(item,'thumb')} alt=""/>:<span className="paper"><FileText/></span>}
          <span className="blurb"><small>{item.ticket}<time>{day(item)}</time></small>
            <strong>{title(item)}</strong><em>{item.kind==='image'?time(item):item.file.split('/')[0]}</em></span>
        </button>)}
      </div>
    </aside>
    {!current?<main className="empty">{items.length?'No matches':'Reading the ticket archive…'}</main>:
    <main>
      <div className="bar">
        <div className="headline"><small>{current.ticket} <em>/</em> {current.project}</small>
          <h1>{title(current)}</h1></div>
        <div className="actions">
          {kind==='image'&&<button className={following?'follow':''} onClick={()=>select(following?current.id:'')} title="Follow the newest screenshot">
            {following?<Pause/>:<Play/>}<span>{following?'Following':'Follow latest'}</span></button>}
          <button title="Copy link" aria-label="Copy link" onClick={share}>{copied?'Copied':<Copy/>}</button>
          {kind==='image'&&<button title={zoom?'Fit image':'Actual size'} onClick={()=>setZoom(!zoom)}>{zoom?<ZoomOut/>:<ZoomIn/>}</button>}
          <button title={focus?'Show sidebar':'Focus view'} onClick={()=>setFocus(!focus)}>{focus?<Minimize2/>:<Maximize2/>}</button>
        </div>
      </div>
      {kind==='image'?<div className={'canvas '+(zoom?'zoom':'')} key={current.id}>
        <img src={source(current,'image')} alt={title(current)} onClick={()=>setZoom(!zoom)}/>
      </div>:<div className="reading" key={current.id}><Reader item={current} anchor={hash[1]}/></div>}
      <footer><div className="filename" title={current.file}>{current.file}</div>
        <time>{day(current)} · {time(current)}</time>
        <div className="pages"><button title="Newer" disabled={position<=0} onClick={()=>go(-1)}><ArrowLeft/></button>
        <span>{position+1} / {results.length.toLocaleString()}</span>
        <button title="Older" disabled={position===results.length-1} onClick={()=>go(1)}><ArrowRight/></button></div>
      </footer>
    </main>}
  </div>
}
createRoot(document.getElementById('root')!).render(<Provider store={store}><App/></Provider>)

import {Editor} from '../files/editor'
import type {Shared} from '../files/shared'
import type {Props} from '../../api'
import type {Doc} from './document'
declare const React:typeof import('react')
type State={shared:Shared|null,unavailable:boolean,total:number,pending:number,offset:number,phrase:string,items:Pick<Doc,'id'|'title'>[],doc:Doc|null}
const blank=():Doc=>({id:0,title:'',body:'',revision:0})
export default function Notebook({state:s,busy,act,refresh}:Props<State>){
  const [draft,set]=React.useState(s.doc||blank)
  const [dirty,mark]=React.useState(false)
  const [creating,create]=React.useState(false)
  const [failed,fail]=React.useState(false)
  const saving=React.useRef(false)
  const version=React.useRef(0)
  const edit=(patch:Partial<Doc>)=>{
    version.current++
    set(prev=>({...prev,...patch}))
    mark(true)
    fail(false)
  }
  React.useEffect(()=>{
    if(!saving.current&&!dirty&&!creating)set(s.doc||blank())
  },[s.doc?.id,s.doc?.revision,dirty,creating])
  React.useEffect(()=>{
    if(!s.pending||s.phrase)return
    const id=setTimeout(()=>void refresh(),1000)
    return ()=>clearTimeout(id)
  },[s,refresh])
  const save=async()=>{
    if(saving.current||!draft.title.trim())return
    saving.current=true
    const submitted=version.current
    const ok=await act('save',draft)
    saving.current=false
    if(!ok){fail(true);return}
    create(false)
    // The client commits the reply to Redux before resolving act. If the
    // writer kept typing, take only the new identity and revision from it.
    const saved=latest.current
    if(saved)set(prev=>({...prev,id:saved.id,revision:saved.revision}))
    mark(submitted!==version.current)
  }
  const latest=React.useRef(s.doc)
  latest.current=s.doc
  React.useEffect(()=>{
    if(!dirty||failed||busy||!draft.title.trim())return
    const id=setTimeout(()=>void save(),666)
    return ()=>clearTimeout(id)
  },[dirty,draft,busy,failed])
  if(s.shared)return <Editor key={s.shared.generation} state={s.shared} act={act} busy={busy}/>
  const locked=busy||dirty
  return <section>
    <div className="line"><h1>Notebook</h1><button disabled={locked} onClick={()=>{set(blank());create(true)}}>New document</button></div>
    <form onSubmit={e=>{e.preventDefault();void act('find',{q:new FormData(e.currentTarget).get('q')})}}>
      <input name="q" type="search" aria-label="Full-text search" placeholder="Search titles and text" maxLength={128}/>
      <button className="quiet" disabled={locked}>Search</button>
    </form>
    <div className="book">
      <aside>
        <small>{s.phrase?'Matches · '+s.phrase:s.total+(s.total===1?' document':' documents')}</small>
        {s.phrase&&!s.items.length&&<p className="hint">{s.unavailable?'Search unavailable. Try again when Indexer is ready.':'No matching documents'}</p>}
        {s.phrase&&s.items.length===8&&<p className="hint">Top 8 results · refine your phrase</p>}
        {s.items.map(d=><button key={d.id} className="flat" aria-pressed={!creating&&d.id===draft.id} disabled={locked}
          onClick={()=>{create(false);void act('open',{id:d.id})}}>{d.title}</button>)}
        {s.phrase&&<button className="quiet" disabled={locked} onClick={()=>void act('find',{q:''})}>Show all</button>}
        {!s.phrase&&<div className="line">
          {s.offset>0&&<button className="quiet" disabled={locked} onClick={()=>void act('page',{start:s.offset-8})}>Earlier</button>}
          {s.offset+8<s.total&&<button className="quiet" disabled={locked} onClick={()=>void act('page',{start:s.offset+8})}>More</button>}
        </div>}
      </aside>
      <div className="paper">
        <input aria-label="Title" value={draft.title} maxLength={128} placeholder="Untitled document" onChange={e=>edit({title:e.target.value})}/>
        <textarea aria-label="Document text" maxLength={2048} value={draft.body} placeholder="Start writing…" onChange={e=>edit({body:e.target.value})}/>
        <div className="line hint" role="status">
          {failed?<button disabled={busy} onClick={()=>{fail(false);void save()}}>Retry save</button>:
            dirty?(draft.title.trim()?'Saving…':'Enter a title'):draft.id?'Saved · revision '+draft.revision:'New draft'}
          {(dirty||creating)&&<button className="quiet" disabled={busy} onClick={()=>{
            set(s.doc||blank());create(false);mark(false);fail(false)
          }}>Discard draft</button>}
          <span>{s.pending?s.pending+' awaiting index':'Index current'}</span>
        </div>
      </div>
    </div>
  </section>
}

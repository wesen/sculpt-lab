import {Box, ChevronLeft, ChevronRight, Code2, Globe2, HardDrive, LayoutGrid, LibraryBig,
        Network, NotebookPen, PencilLine, Search, X, CircuitBoard} from 'lucide-react'

export type Child={name:string, deps:string[], bytes?:number, caps?:number, exited?:boolean}
type Side='index'|'providers'|'clients'
export type Inspector={children:Child[], selected:string, search:string, index:number, providers:number, clients:number}
export const initialInspector:Inspector={children:[],selected:'wm',search:'',index:0,providers:0,clients:0}

const known:Record<string,[string,typeof Box]>={
  notes:['Notes',NotebookPen],notes_store:['Notes storage',HardDrive],notes_bus:['Notes bus',Network],
  browser:['Web',Globe2],panel:['Folio',LibraryBig],pad:['Sketch',PencilLine],shell:['Atlas',LayoutGrid],
  wm:['Window manager',LayoutGrid],gui:['Compositor',LayoutGrid],hardware:['Hardware',CircuitBoard],
  js_store:['Storage',HardDrive],js_bus:['Service bus',Network],js_console:['Console',Code2],
  js_monitor:['Monitor',Code2],js_notices:['Notices',Code2],depot_rom:['Package data',HardDrive],
  system_clock:['System clock',CircuitBoard],nic:['Network driver',Network]
}
function label(name:string):[string,typeof Box] {
  return Object.hasOwn(known,name)?known[name]:[name.replaceAll('_',' '),Box]
}
const ram=(bytes?:number)=>bytes===undefined?'—':bytes<1048576?
  Math.round(bytes/1024)+' KiB':(bytes/1048576).toFixed(1)+' MiB'
export function matches(s:Inspector) {
  const query=s.search.toLowerCase()
  return s.children.filter(c=>(c.name+' '+label(c.name)[0]).toLowerCase().includes(query))
}

type Props={state:Inspector,change:(patch:Partial<Inspector>)=>void,close:()=>void}
export function Components({state:s,change,close}:Props) {
  const rows=matches(s)
  const byName=new Map(s.children.map(c=>[c.name,c]))
  const item=byName.get(s.selected) || s.children[0]
  const select=(selected:string)=>change({selected,providers:0,clients:0})
  function page<T,>(side:Side,all:T[],size:number) {
    const last=Math.max(0,Math.ceil(all.length/size)-1)
    const n=Math.min(s[side],last)
    const control=last>0 && <div className="pages">
      <button disabled={!n} aria-label={'Previous '+side} onClick={()=>change({[side]:n-1})}><ChevronLeft/></button>
      {n+1} / {last+1}
      <button disabled={n===last} aria-label={'Next '+side} onClick={()=>change({[side]:n+1})}><ChevronRight/></button>
    </div>
    return {visible:all.slice(n*size,(n+1)*size),control}
  }
  // The fixed 1080p desktop leaves 780px for 60px directory rows and
  // 640px for 80px connection rows. Paging also works on a mouse without a wheel.
  const index=page('index',rows,13)
  const [title,Icon]=label(item?.name||'')
  function branch(side:'providers'|'clients',caption:string,names:string[]) {
    const list=page(side,names,8)
    return <div className={'branch '+side}>
      <div className="columnTitle">{caption}<b>{names.length}</b>{list.control}</div>
      <div className="peers">
        {!names.length && <span className="empty">No {caption.toLowerCase()} reported</span>}
        {list.visible.map(name=>{
          const [nameLabel,Symbol]=label(name)
          const peer=byName.get(name)
          return <div key={name} className="peer">
            <button disabled={!peer} onClick={()=>select(name)}>
              <Symbol/><div><strong>{nameLabel}</strong><code>{name}</code></div>
              {peer && <ChevronRight/>}
            </button>
          </div>
        })}
      </div>
    </div>
  }
  return <div data-layer="0" className="inspector" role="dialog" aria-label="System components">
    <div className="directory">
      <div className="directoryTitle"><Network/>Components <small>{s.children.length}</small></div>
      <div className="filter"><Search/>{s.search||'Type to filter components'}{s.search &&
        <button aria-label="Clear filter" onClick={()=>change({search:'',index:0})}><X/></button>}</div>
      <div className="directoryRows">
        {index.visible.map(c=>{
          const [name,Symbol]=label(c.name)
          return <button key={c.name} className={c.name===item.name?'current':''} onClick={()=>select(c.name)}>
            <Symbol/><div><strong>{name}</strong><code>{c.name}</code></div>
            <em>{c.exited?'Exited':ram(c.bytes)}</em>
          </button>
        })}
        {!rows.length && <div className="empty">{s.children.length?'No matching components':'Waiting for Sculpt…'}</div>}
      </div>
      <div className="directoryFoot">{rows.length} listed {index.control}</div>
    </div>
    <div className="details">
      <div className="tools"><span>Sculpt</span> / Component inspector
        <button aria-label="Close components" onClick={close}><kbd>Esc</kbd><X/></button>
      </div>
      {item && <>
        <div className="summary">
          <div className="emblem"><Icon/></div>
          <div><h1>{title}</h1><code>{item.name}</code></div>
          <div className="metric"><small>RAM used</small><b>{ram(item.bytes)}</b></div>
          <div className="metric"><small>Capabilities used</small><b>{item.caps??'—'}</b></div>
        </div>
        <div className="map">
          {branch('providers','Providers',[...new Set(item.deps)].sort())}
          <div className="subject">
            <div><Icon/><strong>{title}</strong><code>{item.name}</code><span>{item.exited?'Exited':'Reported by Sculpt'}</span></div>
          </div>
          {branch('clients','Clients',s.children.filter(c=>c.deps.includes(item.name)).map(c=>c.name))}
        </div>
        <div className="explain">The selected component uses providers on the left. Clients on the right depend on it.
          <span>Configured routes · Live resource usage</span>
        </div>
      </>}
    </div>
  </div>
}

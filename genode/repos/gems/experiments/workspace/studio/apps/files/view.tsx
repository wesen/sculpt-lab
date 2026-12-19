import type {Entry,Props} from '../../api'
import {documents,editable,type Shared} from './shared'
import {Editor} from './editor'
type State={path:string,entries:Entry[],shared:Shared|null,message:string}
export default function Files({state:{path,entries,shared,message},act,refresh,busy}:Props<State>){
  if(shared)return <Editor key={shared.generation} state={shared} act={act} busy={busy}/>
  return <section>
    <div className="line">
      <h1>Files</h1>
      <button className="quiet" disabled={busy} onClick={()=>void refresh()}>Refresh</button>
      {path===documents&&<button disabled={busy} onClick={()=>act('create')}>New file</button>}
    </div>
    <div className="line location">
      <button disabled={busy} onClick={()=>act('open',{name:path===documents?'/data':'/'})}>{path===documents?'Data':'Root'}</button>
      <code>{path}</code>
      {path!==documents&&<button className="quiet" disabled={busy} onClick={()=>act('open',{name:documents})}>Documents</button>}
      <span className="hint">{entries.length} {entries.length===1?'entry':'entries'}</span>
    </div>
    <table><thead><tr><th>Name</th><th>Opens in</th><th className="num">Bytes</th></tr></thead>
      <tbody>{entries.map(e=>{
        const target=path==='/'?'/'+e.name:path+'/'+e.name
        const directory=e.directory&&['/data','/tmp','/dev',documents].includes(target)
        const text=!e.directory&&path===documents&&editable(e.name)
        return <tr key={e.name}>
          <td>{directory?<button className="flat" disabled={busy} onClick={()=>act('open',{name:target})}>▸ {e.name}</button>:
            text?<button className="flat" disabled={busy} onClick={()=>act('edit',{name:e.name})}>{e.name}</button>:e.name}</td>
          <td>{text?<button className="quiet" disabled={busy} onClick={()=>act('launch',{name:e.name})}>
            {e.name.endsWith('.md')?'Notebook':'Files'} ↗</button>:e.directory?'Directory':e.name.endsWith('.db')?'SQLite':'—'}</td>
          <td className="num">{e.directory?'—':e.size.toLocaleString()}</td>
        </tr>
      })}</tbody></table>
    {!entries.length&&<p>Empty directory</p>}
    <p className="hint" role="status">{message||(path===documents?'Choose a filename to edit here, or its application to open there.':'Read-only · records filesystem')}</p>
  </section>
}

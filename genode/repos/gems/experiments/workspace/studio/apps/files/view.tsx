import type {Entry,Props} from '../../api'
export default function Files({state:{path,entries},act,refresh,busy}:Props<{path:string,entries:Entry[]}>){
  return <section>
    <div className="line"><h1>Files</h1><button className="quiet" onClick={()=>void refresh()}>Refresh</button></div>
    <div className="line location">
      <button disabled={busy} onClick={()=>act('open',{name:'/'})}>Root</button>
      <code>{path}</code><span className="hint">{entries.length} entries</span>
    </div>
    <table><thead><tr><th>Name</th><th>Kind</th><th className="num">Bytes</th></tr></thead>
      <tbody>{entries.map(e=><tr key={e.name}>
        <td>{e.directory&&path==='/'?<button className="flat" disabled={busy} onClick={()=>act('open',{name:'/'+e.name})}>▸ {e.name}</button>:e.name}</td>
        <td>{e.directory?'Directory':e.name.endsWith('.db')?'SQLite':'Entry'}</td>
        <td className="num">{e.directory?'—':e.size.toLocaleString()}</td>
      </tr>)}</tbody></table>
    {!entries.length&&<p>Empty directory</p>}
    <p className="hint">Read-only · records filesystem</p>
  </section>
}

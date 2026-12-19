import type {Props,Inspection,Release} from '../../api'
declare const React:typeof import('react')
export default function Console({state:s,act,refresh,busy}:Props<Inspection<Release>>){
  const [id,pick]=React.useState('tasks')
  const app=s.apps.find(a=>a.id===id)||s.apps[0]
  return <section>
    <div className="line"><h1>Developer console</h1><button className="quiet" onClick={()=>void refresh()}>Refresh</button></div>
    <div className="services">
      <aside>{s.apps.map(a=><button className="flat" key={a.id} aria-pressed={app.id===a.id} onClick={()=>pick(a.id)}>
        {a.title}<span>{a.candidate?'↑ ':''}v{a.version}</span></button>)}</aside>
      <div className="details">
        <small>{app.state} · epoch {app.epoch}</small>
        <h2>{app.title} · v{app.version}</h2>
        {app.candidate?<button disabled={busy} onClick={()=>act('deploy',{id:app.id,version:app.candidate})}>Deploy v{app.candidate}</button>:
          <div className="hint">No staged release</div>}
        <p>Exports · {app.exports.join(', ')||'None'}</p>
        <p>Imports · {app.imports.join(', ')||'None'}</p>
        <p>{app.profile?.completed||0} calls · {app.profile?.failed||0} failed</p>
        <small>Recent activity</small>
        <pre>{app.logs.join('\n')||'No activity'}</pre>
      </div>
    </div>
    <p className="hint">Stage a trusted application with studio stage, then refresh this list.</p>
  </section>
}

import type {Props,Inspection,Release} from '../../api'
declare const React:typeof import('react')
import type {Draft} from './service'
type Workbench=Inspection<Release>&{opened?:Draft,revision:number,message:string}
const initial:Draft={id:'dev_counter',
service:`return function counter(api) {
  let value = 0
  return {
    snapshot: () => ({ value }),
    actions: {
      increment: async () => {
        value += 1
        await api.log('value ' + value)
      }
    }
  }
}`,
view:`return function View({state,act,busy}) {
  const h = React.createElement
  return h('section', null,
    h('h1', null, 'Count · ' + state.value),
    h('button', {
      disabled: busy,
      onClick: () => act('increment')
    }, 'Increment'))
}`}
function Editor({state:s,act,busy,refresh}:Props<Workbench>){
  const [draft,edit]=React.useState(s.opened||initial)
  const app=s.apps.find(a=>a.id===draft.id)
  const send=(action:string)=>act('edit',{...draft,action})
  return <div className="editor">
    <div className="line"><input aria-label="Project" value={draft.id} onChange={e=>edit({...draft,id:e.target.value})}/>
      <button className="quiet" disabled={busy||!app} onClick={()=>send('open')}>Open</button>
      <button className="quiet" disabled={busy||!app?.epoch} onClick={()=>send('restart')}>Restart</button>
      <button disabled={busy} onClick={()=>send('run')}>Run project</button>
    </div>
    <div className="code">{(['service','view'] as const).map(k=><label key={k}><small>{k}.js</small>
      <textarea spellCheck={false} value={draft[k]} onChange={e=>edit({...draft,[k]:e.target.value})}/></label>)}</div>
    <div className="line"><b>{s.message||'Local project · no network or database'}</b>
      <button className="quiet" onClick={()=>void refresh()}>Read logs</button></div>
    <pre>{app?.logs.join('\n')||'Run to create a worker and a window.'}</pre>
  </div>
}
export default function Console({state:s,act,refresh,busy}:Props<Workbench>){
  const [code,toggle]=React.useState(false)
  const [id,pick]=React.useState('tasks')
  const app=s.apps.find(a=>a.id===id)||s.apps[0]
  return <section>
    <div className="line"><h1>Developer console</h1><button className="quiet" onClick={()=>toggle(!code)}>{code?'Services':'Code editor'}</button>
    <button className="quiet" onClick={()=>void refresh()}>Refresh</button></div>
    <div hidden={!code}><Editor key={s.revision} state={s} busy={busy} act={act} refresh={refresh}/></div>
    {!code&&<><div className="services">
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
    <p className="hint">Stage a trusted application with studio stage, then refresh this list.</p></>}
  </section>
}

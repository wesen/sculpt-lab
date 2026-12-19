import type {Props,Inspection} from '../../api'
import {children} from './report'
declare const React:typeof import('react')
export default function Monitor({state:s,refresh}:Props<Inspection>){
  const [live,set]=React.useState(true)
  React.useEffect(()=>{
    if(!live)return
    const timer=setInterval(()=>void refresh(),1000)
    return ()=>clearInterval(timer)
  },[live,refresh])
  const rows=children(s.report)
  const stats=s.apps.map(a=>a.profile)
  return <section>
    <div className="line"><h1>Processes</h1>
      <span className="hint">{(s.at/1000000).toFixed(1)} s · manager uptime</span>
      <button className="quiet" onClick={()=>set(!live)}>{live?'Pause':'Resume'}</button></div>
    {!rows.length?<p>Waiting for init report…</p>:<>
    <div className="stats">
      <div><b>{rows.length}</b>Children</div>
      <div><b>{rows.reduce((r,c)=>r+c.mib,0).toFixed(1)}</b>MiB used</div>
      <div><b>{rows.reduce((r,c)=>r+c.caps,0)}</b>Caps used</div>
      <div><b>{stats.reduce((r,p)=>r+(p?.completed||0),0)}</b>Fleet calls</div>
    </div>
    <table><thead><tr>{['ID','Child','MiB','Caps','Calls','Failed','Last ms'].map((t,i)=><th className={i>1?'num':''} key={t}>{t}</th>)}</tr></thead>
      <tbody>{rows.map(r=>{
        const p=s.apps.find(a=>a.id===r.name)?.profile
        return <tr key={r.id}><td>{r.id}</td><td>{r.name}</td><td className="num">{r.mib.toFixed(2)}</td><td className="num">{r.caps}</td>
          <td className="num">{p?.completed??'—'}</td><td className="num">{p?.failed??'—'}</td><td className="num">{p?.lastUs?(p.lastUs/1000).toFixed(2):'—'}</td></tr>
      })}</tbody></table>
    <p className="hint">Used resources from init · RPC durations include provider waits</p></>}
  </section>
}

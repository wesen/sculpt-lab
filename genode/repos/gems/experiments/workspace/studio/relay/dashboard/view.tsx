import type {Props} from '../../api'
declare const React:typeof import('react')
const labels={memory:'Used MiB',capabilities:'Used caps',calls:'Fleet calls'}
type Metric=keyof typeof labels
type Row=Record<Metric,number>&{name:string}
const show=(n:number,m:Metric)=>m==='memory'?n.toFixed(1):String(n)
export default function Dashboard({state:{metrics,rows},refresh}:Props<{metrics:Metric[],rows:Row[]}>){
  const [live,set]=React.useState(true)
  const [metric,select]=React.useState(metrics[0])
  React.useEffect(()=>{
    if(!live)return
    const timer=setInterval(()=>void refresh(),1000) // same sampling period as Monitor
    return ()=>clearInterval(timer)
  },[live,refresh])
  const peak=Math.max(...rows.map(r=>r[metric]),1)
  return <section className="telemetry">
    <div className="row"><h1>Component activity</h1>
      <button onClick={()=>set(!live)}>{live?'Pause':'Resume'}</button>
    </div>
    <div className="measures">{metrics.map(m=>
      <button key={m} aria-pressed={m===metric} onClick={()=>select(m)}>{labels[m]}
        <strong>{show(rows.reduce((v,r)=>v+r[m],0),m)}</strong>
      </button>)}
    </div>
    <p>{rows.length} components · {live?'Sampling once per second':'Paused'} · {labels[metric]}</p>
    {[...rows].sort((a,b)=>b[metric]-a[metric]).map(r=>
      <div className="measure" key={r.name}>
        <span>{r.name}</span><div><i style={{width:r[metric]*100/peak+'%'}}/></div><b>{show(r[metric],metric)}</b>
      </div>)}
    <p>Bar length is relative to the largest component. Calls count completed Fleet RPCs.</p>
  </section>
}

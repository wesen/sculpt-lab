import type {Props} from '../../api'
export default function Tally({state,busy,act}:Props<{total:number,clicks:number}>){
  return <section className="tally">
    <h1>Field observations</h1>
    <div className="count"><strong>{state.total}</strong> observations recorded</div>
    <div className="meter"><div style={{width:Math.min(100,state.total)+'%'}}/></div>
    <p>{state.clicks} entries this session</p>
    <button disabled={busy} onClick={()=>act('count')}>Add observation</button>
  </section>
}

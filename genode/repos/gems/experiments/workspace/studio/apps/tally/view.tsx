import type {Props} from '../../api'
export default function Tally({state,busy,act}:Props<{total:number,clicks:number}>){
  return <section className="tally">
    <h1>Field observations</h1>
    <div className="count"><strong>{state.total}</strong> {state.total===1?'observation':'observations'} recorded</div>
    <div className="meter"><div style={{width:Math.min(100,state.total)+'%'}}/></div>
    <p>{state.clicks} {state.clicks===1?'entry':'entries'} this session</p>
    <button disabled={busy} onClick={()=>act('count')}>Add observation</button>
  </section>
}

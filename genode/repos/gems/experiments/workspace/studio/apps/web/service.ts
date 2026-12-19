import type {Broker,Network,System} from '../../api'
import type {Sample} from '../pulse/service'

export default function web({rpc,worker,get}:Broker & Network & System){
  const pulse=worker('pulse')
  get('/samples',async()=>{
    const samples:Sample[]=[]
    for await(const row of pulse.stream<Sample>('next')){
      samples.push(row)
      if(samples.length===3)break // two adjacent time intervals
    }
    return {samples}
  })
  return {async snapshot(){
    const tasks=JSON.parse(await rpc<string>('tasks','summary',null))
    const notebook=JSON.parse(await rpc<string>('notebook','summary',null))
    return {tasks:{total:tasks.total,done:tasks.done},notebook:{total:notebook.total,pending:notebook.pending}}
  }}
}

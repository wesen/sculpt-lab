import type {Broker,Inspection} from '../../api'
import {children} from '../../apps/monitor/report'
export default function dashboard(api:Broker & {metrics:string[]}){
  return {async snapshot(){
    const sample:Inspection=JSON.parse(await api.rpc<string>('monitor','sample',null))
    const rows=children(sample.report).map(({name,mib,caps})=>({
      name,memory:mib,capabilities:caps,calls:sample.apps.find(a=>a.id===name)?.profile?.completed??0
    }))
    return {metrics:api.metrics,rows}
  }}
}

import type {Broker} from '../../api'
export default function web({rpc}:Broker){
  return {async snapshot(){
    const tasks=JSON.parse(await rpc<string>('tasks','summary',null))
    const notebook=JSON.parse(await rpc<string>('notebook','summary',null))
    return {tasks:{total:tasks.total,done:tasks.done},notebook:{total:notebook.total,pending:notebook.pending}}
  }}
}

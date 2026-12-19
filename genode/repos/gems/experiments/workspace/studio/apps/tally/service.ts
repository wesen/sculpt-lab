import type {Database} from '../../api'
export default function tally({query}:Database){
  let clicks=0
  const total=()=>query<number>('SELECT value FROM counter WHERE id=1')
  const service={
    methods:{total,async count(){await service.actions.count();return total()}},
    snapshot:async()=>({total:await query<number>('SELECT value FROM counter WHERE id=1'),clicks}),
    actions:{
      async count(){
        await query('UPDATE counter SET value=value+1 WHERE id=1 RETURNING value')
        clicks++
      }
    }
  }
  return service
}

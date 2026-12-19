import type {Broker} from '../../api'
export default function reader({rpc,log}:Broker){
  return {methods:{
    async read(){
      const total=await rpc<number>('tally','total',null)
      await log('Observed total '+total)
      return total
    },
    forbidden:()=>rpc<number>('tally','count',null)
  }}
}

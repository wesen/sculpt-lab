import type {Observer} from '../../api'
export default function monitor({observe}:Observer){
  return {snapshot:observe,actions:{},methods:{sample:async()=>JSON.stringify(await observe())}}
}

import {createStore} from './store'
import type {Database} from '../api'

interface Workbench extends Database {
  rpc(app:string, method:string, args:string): Promise<string>
  compute(data:unknown): Promise<unknown>
  desktop(data:unknown): Promise<unknown>
}
export default function relay(api:Workbench){
  const store=createStore(api)
  return {
    snapshot:()=>({}),
    async relay(target:string,payload:any){
      switch(target){
        case 'store':return store(payload)
        case 'agent':return JSON.parse(await api.rpc('vault','run',JSON.stringify(payload)))
        case 'compute':return api.compute(payload)
        case 'desktop':return api.desktop(payload)
        default:throw Error('unknown capability')
      }
    }
  }
}

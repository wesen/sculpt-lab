import type {Directory} from '../../api'
export default function files({list}:Directory){
  let path='/data'
  return {
    methods:{list:async(name:string)=>JSON.stringify(await list(name))},
    actions:{open({name}:{name:string}){path=name}},
    async snapshot(){
      const entries=await list(path)
      entries.sort((a,b)=>Number(b.directory)-Number(a.directory)||a.name.localeCompare(b.name))
      return {path,entries}
    }
  }
}

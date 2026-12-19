import type {Operator} from '../../api'
export default function developer({observe,deploy}:Operator){
  const apply=({id,version}:{id:string,version:number})=>deploy(id,version)
  return {
    snapshot:observe,
    methods:{inspect:async()=>JSON.stringify(await observe()),deploy:(text:string)=>apply(JSON.parse(text))},
    actions:{deploy:apply}
  }
}

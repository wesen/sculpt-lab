import type {Operator} from '../../api'
export type Draft={id:string,service:string,view:string}
type Editor=Operator & {
  project(action:'open',draft:{id:string}):Promise<Draft>
  project(action:'run'|'restart',draft:{id:string}):Promise<{id:string,version:number,epoch:number}>
}
export default function developer({observe,deploy,project}:Editor){
  const apply=({id,version}:{id:string,version:number})=>deploy(id,version)
  let opened:Draft|undefined,revision=0,message=''
  async function edit({action,...draft}:Draft & {action:'open'|'run'|'restart'}){
    try{
      if(action==='open'){
        opened=await project(action,draft)
        revision++
        message='Loaded '+draft.id
      }else{
        const p=await project(action,draft)
        message=p.id+' · v'+p.version+' · epoch '+p.epoch
      }
    }catch(e){message=e instanceof Error?e.message:String(e)}
  }
  return {
    snapshot:async()=>({...await observe(),opened,revision,message}),
    methods:{inspect:async()=>JSON.stringify(await observe()),deploy:(text:string)=>apply(JSON.parse(text))},
    actions:{deploy:apply,edit}
  }
}

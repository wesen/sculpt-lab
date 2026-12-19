import type {SharedText} from '../../api'

export type Edit={name:string,body:string,expected:string|null}
export type Shared={name:string,body:string|null,generation:number,error?:string}
export const documents='/data/Documents'
export const editable=(name:string)=>/^[a-zA-Z0-9][a-zA-Z0-9 ._-]*\.(txt|md)$/.test(name)&&name.length<=128

// The worker keeps the last acknowledged text. A React draft lives until
// the user saves, discards or explicitly reloads it.
export function sharedEditor({readFile,writeFile}:SharedText){
  let current:Shared|null=null, generation=0
  async function openfile(name:string){
    if(current&&current.name!==name)throw Error('Close the current file first')
    const body=await readFile(name)
    current={name,body,generation}
    return name
  }
  async function write({name,body,expected}:Edit){
    const bytes=await writeFile(name,body,expected)
    if(current?.name===name)current={...current,body}
    return bytes
  }
  return {
    current:()=>current,
    openfile,
    write:(args:string)=>write(JSON.parse(args)),
    actions:{
      async savefile(edit:Edit){
        if(!current)return
        try{
          await write(edit)
          current={name:edit.name,body:edit.body,generation:++generation}
        }catch(e){current.error=e instanceof Error?e.message:'Save failed'}
      },
      async reloadfile(){
        if(!current)return
        try{
          const body=await readFile(current.name)
          current={name:current.name,body,generation:++generation}
        }catch(e){current.error=e instanceof Error?e.message:'Reload failed'}
      },
      closefile(){current=null}
    },
    create(){current={name:'',body:null,generation:++generation}}
  }
}

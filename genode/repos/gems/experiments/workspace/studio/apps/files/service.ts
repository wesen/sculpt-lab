import type {Directory,Broker,SharedText} from '../../api'
import {documents,sharedEditor} from './shared'

export default function files(api:Directory & Broker & SharedText){
  const editor=sharedEditor(api)
  let path=documents,message=''
  async function open(name:string){
    if(name.endsWith('.md')){
      await api.rpc<string>('notebook','openfile',name)
      message='Opened '+name+' in Notebook'
      return 'notebook'
    }
    await editor.openfile(name)
    return 'files'
  }
  return {
    methods:{
      list:async(name:string)=>JSON.stringify(await api.list(name)),
      read:api.readFile,write:editor.write,open
    },
    actions:{
      ...editor.actions,
      open({name}:{name:string}){path=name;message=''},
      create(){editor.create();message=''},
      async edit({name}:{name:string}){
        try{await editor.openfile(name);message=''}
        catch(e){message=e instanceof Error?e.message:'Open failed'}
      },
      async launch({name}:{name:string}){
        try{await open(name)}
        catch(e){message=e instanceof Error?e.message:'Open failed'}
      }
    },
    async snapshot(){
      const shared=editor.current()
      const entries=shared?[]:await api.list(path)
      entries.sort((a,b)=>Number(b.directory)-Number(a.directory)||a.name.localeCompare(b.name))
      return {path,entries,shared,message}
    }
  }
}

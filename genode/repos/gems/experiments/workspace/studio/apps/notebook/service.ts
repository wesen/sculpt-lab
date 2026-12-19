import type {Database,Broker,SharedText} from '../../api'
import {documentFields,type Doc} from './document'
import {sharedEditor} from '../files/shared'
export default function notebook(api:Database & Broker & SharedText){
  const {query,rpc}=api
  const editor=sharedEditor(api)
  let selected=0,offset=0,phrase=''
  const summary=()=>query<{total:number,pending:number}>(`SELECT json_object('total',count(*),
    'pending',coalesce(sum(indexed<revision),0)) FROM docs`)
  const fields="json_object('id',id,'title',title,'body',body,'revision',revision)"
  const read=(id:number)=>query<Doc|null>(`SELECT ${fields} FROM docs WHERE id=json_extract(?1,'$.id')`,{id})
  const search=(q:string)=>rpc<string>('indexer','search',q)
  async function save(input:Doc){
    const doc=documentFields(input)
    const result=await query<number>(doc.id?
      `UPDATE docs SET title=json_extract(?1,'$.title'),body=json_extract(?1,'$.body'),revision=revision+1
        WHERE id=json_extract(?1,'$.id') AND revision=json_extract(?1,'$.revision') RETURNING id`:
      `INSERT INTO docs(title,body,revision) VALUES(json_extract(?1,'$.title'),json_extract(?1,'$.body'),1) RETURNING id`,doc)
    if(!result)throw Error('revision changed')
    return result
  }
  return {
    methods:{
      openfile:editor.openfile,savefile:editor.write,
      summary:async()=>JSON.stringify(await summary()),
      read:async(id:number)=>JSON.stringify(await read(id)),
      save:(text:string)=>save(JSON.parse(text)),search
    },
    actions:{
      ...editor.actions,
      async save(doc:Doc){selected=await save(doc);phrase='';offset=0},
      open({id}:{id:number}){selected=id},
      page({start}:{start:number}){offset=Math.max(0,start)},
      find({q}:{q:string}){phrase=q.trim();offset=0}
    },
    async background(){
      const row=await query<Doc|null>(`SELECT ${fields} FROM docs WHERE indexed<revision ORDER BY id LIMIT 1`)
      if(!row)return false
      if(await rpc('indexer','index',JSON.stringify(row))!==row.revision)throw Error('index revision')
      await query(`UPDATE docs SET indexed=revision WHERE id=json_extract(?1,'$.id')
        AND revision=json_extract(?1,'$.revision') RETURNING id`,row)
      return true
    },
    async snapshot(){
      const counts=await summary()
      let items,unavailable=false
      if(phrase){
        // An offline index must not prevent opening the editor or clearing search.
        try{items=JSON.parse(await search(phrase))}
        catch{items=[];unavailable=true}
      }else items=await query(
        `SELECT json_group_array(json_object('id',id,'title',title))
         FROM (SELECT id,title FROM docs ORDER BY id DESC LIMIT 8 OFFSET json_extract(?1,'$.offset'))`,{offset})
      if(!selected&&items.length)selected=items[0].id
      return {...counts,shared:editor.current(),items,unavailable,phrase,offset,doc:selected?await read(selected):null}
    }
  }
}

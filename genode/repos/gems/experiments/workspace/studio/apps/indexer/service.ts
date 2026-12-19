import type {Database} from '../../api'
import {documentFields} from '../notebook/document'

export default function indexer({query}:Database){
  return {methods:{
    async index(text:string){
      const doc=documentFields(JSON.parse(text))
      if(!doc.id||!doc.revision)throw Error('missing revision')
      // Database::scalar accepts a successful write with no returned rows.
      await query(`INSERT OR REPLACE INTO terms(rowid,title,body)
        VALUES(json_extract(?1,'$.id'),json_extract(?1,'$.title'),json_extract(?1,'$.body'))`,doc)
      return doc.revision
    },
    async search(phrase:string){
      if(!phrase.trim())return '[]'
      const matches=await query(`SELECT json_group_array(json_object('id',rowid,'title',title))
        FROM (SELECT rowid,title FROM terms WHERE terms MATCH json_extract(?1,'$.phrase')
              ORDER BY rank LIMIT 8)`,{phrase:'"'+phrase.replaceAll('"','""')+'"'})
      return JSON.stringify(matches)
    }
  }}
}

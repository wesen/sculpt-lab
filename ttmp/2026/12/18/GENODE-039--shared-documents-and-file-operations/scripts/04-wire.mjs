// Run 02-browser.mjs first to compile both packages. Measure payloads, not heap size or timing.
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const pkg=id=>JSON.parse(readFileSync(new URL('../sources/local/'+id+'.json',import.meta.url)))
const docs=new Map()
const api={
  async writeFile(name,body){docs.set(name,body);return Buffer.byteLength(body)},
  async readFile(name){return docs.get(name)},
  async list(){return []},
  async query(sql){return sql.includes('count(*)')?{total:0,pending:0}:[]}
}
const bytes=object=>Buffer.byteLength(JSON.stringify(object))
const f=pkg('files'), n=pkg('notebook')
const files=new Function(f.service)()(api), notebook=new Function(n.service)()(api)
async function snapshot({id,title,version,view,css,html},service){
  return bytes({independent:true,choices:[],id,title,version,view,css,html,instance:1,generation:1,state:await service.snapshot()})
}
console.log('Sample | Input | Records write | Studio call | Files view | Notebook view')
for(const [kind,body] of [['ASCII','a'.repeat(2048)],['UTF8','é'.repeat(1024)],['U+0001','\x01'.repeat(2048)]]){
  const name='x'.repeat(124)+'.txt'
  const edit={name,body,expected:body}
  docs.set(name,body)
  await files.methods.open(name)
  await notebook.methods.openfile(name)
  const data=[Buffer.byteLength(body),bytes({op:'writefile',...edit}),
    bytes({op:'call',id:'files',method:'write',args:JSON.stringify(edit)}),
    await snapshot(f,files),await snapshot(n,notebook)]
  assert.ok(data.every(n=>n<=65536))
  console.log([kind,...data].join(' | '))
}

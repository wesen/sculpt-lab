// Replay the actual bundled JavaScript with the transport replaced by microtasks.
import {readFileSync,mkdtempSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {execFileSync} from 'node:child_process'
import {runInNewContext} from 'node:vm'
import {DatabaseSync} from 'node:sqlite'
import assert from 'node:assert/strict'
const ws='repos/gems/experiments/workspace'
const tmp=mkdtempSync(tmpdir()+'/fleet-')
const send=(f,k,r)=>queueMicrotask(()=>f(k,JSON.stringify(r)))
const requests=new Map()
let token=0,ack,graph
function context(id){
  const db=new DatabaseSync(':memory:')
  const source=readFileSync('depot/lab/raw/'+(id?'fleet':'manager')+'/local/service.js','utf8')
  function host(op,n,s){
    if(op==='time')return Math.floor(performance.now()*1000)
    if(op==='graph'){graph=s;return true}
    if(op==='state')return ''
    if(op==='source')return 'fleet -> '+requests.get(n).id+' -> control'
    if(op==='ack'){ack(JSON.parse(s));return true}
    if(op==='reply'){
      const call=requests.get(n)
      requests.delete(n)
      queueMicrotask(()=>call.f(call.op,s))
      return true
    }
    if(op==='inbox'||op==='control'){
      const t=++token
      requests.set(t,{f,op,id})
      queueMicrotask(()=>manager(String(t),s))
      return true
    }
    if(op==='call'){
      const {sql,args,init}=JSON.parse(s)
      if(init)db.exec(sql)
      const row=init?null:db.prepare(sql).get(...(sql.includes('?1')?[{'1':args}]:[]))
      send(f,'response',{value:row?JSON.parse(Object.values(row)[0]):null})
      return true
    }
    if(op==='log')console.log(id||'manager',s)
    return true
  }
  const f=runInNewContext(source,{host})
  f('start','')
  return f
}
const manager=context()
const cmd=(op,id,extra={})=>new Promise(resolve=>{ack=resolve;send(manager,'operator',{op,id,...extra})})
const call=(id,method,args=null)=>cmd('call',id,{method,args})
let tally
for(const id of ['tasks','tally','reader']){
  const path=tmp+'/'+id+'.json'
  execFileSync('node',['studio/build.mjs','studio/apps/'+id,path],{cwd:ws})
  const p=JSON.parse(readFileSync(path,'utf8'))
  if(id==='tally')tally=p
  assert.equal((await cmd('install',id,{package:p})).state,'stopped')
  assert.equal((await cmd('start',id)).state,'starting')
  context(id)
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal((await cmd('inspect',id)).state,'ready')
}
writeFileSync(tmp+'/config',graph)
execFileSync('tool/hid',['check',tmp+'/config'])
assert.deepEqual(await call('tasks','add','A record'),{value:1})
assert.deepEqual(await call('tally','count'),{value:1})
assert.deepEqual(await call('reader','read'),{value:1})
assert.deepEqual(await call('reader','forbidden'),{error:'grant'})
assert.deepEqual(await call('tally','count',5),{error:'argument type'})
assert.deepEqual(await cmd('discover','reader'),{'tally.total':{args:'null',result:'number'}})
const replacement={...tally,version:2,service:tally.service.replace('value=value+1','value=value+5')}
assert.equal((await cmd('reload','tally',{package:replacement})).version,2)
assert.deepEqual(await call('tally','count'),{value:6})
assert.deepEqual(await call('reader','read'),{value:6})
await cmd('stop','tally')
assert.deepEqual(await cmd('discover','reader'),{})
assert.deepEqual(await call('tasks','size'),{value:1})
console.log('PASS isolated contexts, grant, type, relay, reload and stop')

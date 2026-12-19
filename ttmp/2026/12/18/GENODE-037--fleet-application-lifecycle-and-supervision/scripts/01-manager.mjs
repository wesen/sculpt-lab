// Execute the same manager functions as the staged runtime with a captured graph port.
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const source=name=>readFileSync('repos/gems/experiments/workspace/studio/fleet/'+name+'.js','utf8')
const graphs=[],writes=[]
const host=(op,id,value)=>{
  if(op==='graph')graphs.push(value)
  if(op==='source')return 'fleet -> tasks -> control'
  return true
}
const call=async r=>{
  assert.ok(Buffer.byteLength(JSON.stringify(r))<=65536)
  writes.push(r)
  return {value:1}
}
const manager=new Function('host','call','log',source('policy')+'\n'+source('manager')+
  '\ncatalogQueue=Promise.resolve();return {command,installed,running,receive,supervise,handle}')(
  host,call,()=>{})
const {command,installed,running,receive,supervise,handle}=manager
const app=(id,imports=[])=>({id,imports,version:1,title:id,window:false,database:'none',network:false,
  resources:{ram:64,caps:1024},exports:{read:{args:'null',result:'number'}},service:'return ()=>({})',
  view:'',css:'',schema:'',html:''})
const p=app('a',['b.read']),q=app('b')
installed.set('a',p)
const start=()=>command({op:'start',id:'a'})
await assert.rejects(start(),/missing b.read/)
installed.set('b',q)
p.imports=['b.absent']
await assert.rejects(start(),/missing b.absent/)
p.imports=['b.read']
q.imports=['a.read']
await assert.rejects(start(),/dependency cycle/)
q.imports=[]
q.resources.ram=5120
await assert.rejects(start(),/fleet capacity/)
q.resources.ram=64
assert.equal(graphs.length,0)
console.log('PASS missing provider, missing export, cycle, capacity all before graph publication')
const result=start()
assert.deepEqual([...running.keys()],['b'])
receive(running.get('b'),{})
assert.equal((await result).state,'starting')
assert.deepEqual([...running.keys()],['b','a'])
supervise('state\n+ child a | version: 2 | exited: 1')
assert.equal(running.get('a').epoch,3)
supervise('state\n+ child a | version: 2 | exited: 1')
assert.equal(running.get('a').epoch,3)
supervise('state\n+ child a | version: 3 | exited: 1')
assert.ok(!running.has('a'))
console.log('PASS readiness, one automatic restart, stale exit ignored, repeated exit stopped')
await command({op:'stop',id:'b'})
await assert.rejects(command({op:'uninstall',id:'b'}),/required by a/)
await command({op:'uninstall',id:'a'})
await command({op:'uninstall',id:'b'})
assert.equal(installed.size,0)
const stage={op:'stage',package:app('tasks')}
await command(stage)
await assert.rejects(command(stage),/decline pending/)
await assert.rejects(command({op:'apply',id:'tasks',version:2}),/candidate unavailable/)
await command({op:'decline',id:'tasks',version:1})
assert.equal(installed.size,0)
await command(stage)
await command({op:'apply',id:'tasks',version:1})
const tasks=await command({op:'start',id:'tasks'})
await assert.rejects(handle({op:'project',epoch:tasks.epoch},1),/worker command/)
console.log('PASS uninstall guard, removal, review identity, decline, approval and Console-only project control')
const run={op:'project',action:'run',id:'dev_test',service:'return ()=>({})',view:'return ()=>null',network:true}
await assert.rejects(command({...run,id:'tasks'}),/dev_/)
installed.set('dev_reserved',app('dev_reserved'))
await assert.rejects(command({...run,id:'dev_reserved'}),/reserved/)
for(const key of ['service','view'])await assert.rejects(command({...run,[key]:'9return'}),new RegExp(key+'.js'))
const utf={...run,service:run.service+' //'+ '漢'.repeat(65536/8)}
await command(utf)
assert.equal(installed.get(run.id).network,false)
assert.equal(installed.get(run.id).database,'none')
assert.equal((await command({...run,action:'open'})).service,utf.service)
console.log('PASS namespace, reserved ID, compiler labels, fixed grants, UTF-8 reopen. SDK envelope bytes',Buffer.byteLength(JSON.stringify(writes.at(-1))))

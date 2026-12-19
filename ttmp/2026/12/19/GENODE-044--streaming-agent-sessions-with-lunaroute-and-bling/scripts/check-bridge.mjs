// Emulate only the operator peer. The actual bridge, agent, transfer and
// CLI proxy are the same executables used with QEMU.
import assert from 'node:assert/strict'
import { createConnection, createServer } from 'node:net'
import { spawn, execFile } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { stat } from 'node:fs/promises'
import { promisify } from 'node:util'

const [rr] = process.argv.slice(2)
const socket = '/tmp/test-operator-genode44-'+process.pid
const ctl = socket+'.ctl'
const server = createServer()
server.listen(socket)
await once(server,'listening')
const child = spawn(process.execPath,[rr+'/host/bridge.mjs','--socket',socket,'--fixture'],{stdio:['ignore','pipe','inherit']})
const [qemu] = await once(server,'connection')
const messages = createInterface({input:qemu})[Symbol.asyncIterator]()
async function read() { return JSON.parse((await messages.next()).value) }
function reply(obj) { qemu.write(JSON.stringify(obj)+'\n') }
async function inference(data) {
  const id=++next
  reply({inference:id,data})
  const msg=await read()
  assert.equal(msg.op,'bridge')
  assert.equal(msg.id,id)
  return msg.value
}
let next=0
async function proxy(obj) {
  const c=createConnection(ctl)
  await once(c,'connect')
  c.write(JSON.stringify(obj)+'\n')
  const reply=JSON.parse((await once(c,'data'))[0].toString())
  c.destroy()
  return reply
}
try {
  const banner=once(child.stdout,'data')
  assert.deepEqual(await read(),{op:'list'})
  reply([{id:'vault',state:'ready'}])
  assert.deepEqual(await read(),{op:'call',id:'vault',method:'provision',args:'{"fixture":true}'})
  assert((await inference({op:'lock'})).ok)
  reply({value:true})
  assert((await banner)[0].toString().includes('ready fixture'))
  const mode=((await stat(ctl)).mode & 0o777).toString(8)
  assert.equal(mode,'600')
  for(const op of [{op:'bridge',id:1,value:{}},{op:'call',id:'vault',method:'run'},{op:'call',id:'vault',method:'provision'}]){
    assert((await proxy(op)).error)
  }
  const list=promisify(execFile)(rr+'/../studio',['--socket',ctl,'list'])
  assert.deepEqual(await read(),{op:'list'})
  const limits=await inference({op:'limits'})
  assert(limits.available)
  const {id}=await inference({op:'open',key:'demo'})
  const {run}=await inference({op:'send',id,text:'hello'})
  let complete,events=[]
  do {
    const batch=await inference({op:'poll',id,run})
    complete=batch.done
    events.push(...batch.events)
  } while (!complete)
  assert.equal(events.at(-1).name,'ChatRunFinished')
  assert.equal(events.filter(e=>e.name==='ChatTextPatch').map(e=>e.payload.text).join(''),'Fixture 1 · hello')
  reply([{id:'test'}])
  assert.deepEqual(JSON.parse((await list).stdout),[{id:'test'}])
  assert((await inference({op:'lock'})).ok)
  assert((await inference({op:'open',key:'demo'})).fresh)
  const a=proxy({op:'inspect',id:'a'}),b=proxy({op:'inspect',id:'b'})
  for(let i=0;i<2;i++){
    const cmd=await read()
    reply({id:cmd.id})
  }
  assert.equal((await a).id,'a')
  assert.equal((await b).id,'b')
  console.log(JSON.stringify({kind:'bridge',mode,denied:3,cliList:'passed',inference:next,events:events.length,concurrentReplies:'matched',afterLock:'fresh'}))
}finally{
  child.kill()
  qemu.destroy()
  server.close()
}

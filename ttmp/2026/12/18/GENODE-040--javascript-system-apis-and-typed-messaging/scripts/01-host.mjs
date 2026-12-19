// Run from the source root. Replace native ports and the clock, retain the actual
// worker, manager invocation, receive and application package code.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {mkdirSync,readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {runInNewContext} from 'node:vm'

const out=fileURLToPath(new URL('../sources/local/',import.meta.url))
mkdirSync(out,{recursive:true})
const ws='repos/gems/experiments/workspace'
const read=name=>readFileSync(ws+'/'+name,'utf8')
function bundle(id){
  const path=out+id+'.json'
  execFileSync('node',['studio/build.mjs','studio/apps/'+id,path],{cwd:ws,stdio:'inherit'})
  return JSON.parse(readFileSync(path,'utf8'))
}
const fleet=name=>read('studio/fleet/'+name+'.js')
const pulse=bundle('pulse'),web=bundle('web')
const runtime=read('../services/js/runtime.js').replace('/* application */',()=>fleet('worker'))
let now=0
const manager=new Function('host','log',[fleet('policy'),fleet('manager'),
  'return {check,instance,running,invoke,receive,dispatch,discover}'].join('\n'))(()=>now,()=>{})
const turn=()=>new Promise(resolve=>setImmediate(resolve))

function boot(pkg){
  manager.check(pkg)
  const a=manager.instance(pkg)
  manager.running.set(pkg.id,a)
  const data={a,replies:[],trace:[],due:0}
  const send=(topic,r)=>queueMicrotask(()=>data.event(topic,JSON.stringify(r)))
  async function control(r){
    if(r.op==='boot')return {pkg,epoch:a.epoch}
    if(r.op==='call'){
      try{return {value:await manager.invoke(a,r.id,r.method,r.args)}}
      catch(e){return {error:e.message}}
    }
    throw Error('unexpected control '+r.op)
  }
  function host(op,n,s){
    if(op==='time')return now
    if(op==='alarm')data.due=now+n
    if(op==='log')data.trace.push(s)
    if(op==='http')data.replies.push([n,JSON.parse(s)])
    if(op==='control')control(JSON.parse(s)).then(r=>send(op,r))
    if(op==='inbox')manager.receive(a,JSON.parse(s)).then(r=>send(op,r))
    return true
  }
  data.event=runInNewContext(runtime,{host,trace:data.trace})
  data.event('start','')
  return data
}

const p=boot(pulse)
await turn()
assert.ok(p.a.ready,p.trace.join('\n'))
const call=args=>manager.invoke(null,'pulse','next',args)
assert.equal((await call({after:0})).done,true)
for(const args of [{},{after:0,extra:true},{after:'0'},[],null,Object.create({after:0})])
  await assert.rejects(call(args),/argument type/)
await assert.rejects(call({after:.5}),/invalid cursor/)
await assert.rejects(manager.invoke(p.a,'pulse','next',{after:0}),/grant/)
for(const args of [[],{},{a:{b:'number'}},{A:'number'},{a:'unknown'}])
  assert.throws(()=>manager.check({...pulse,exports:{next:{args,result:'null'}}}),/manifest/)
const bad=boot({...pulse,id:'bad',service:"return ()=>({methods:{next:()=>({seq:0,us:0,done:1})}})"})
await turn()
await assert.rejects(manager.invoke(null,bad.a.pkg.id,'next',{after:0}),/result type/)
console.log('PASS record declarations, invocation, results, cursor domain and grant')

async function wake(worker,stamp=worker.due){
  now=stamp
  worker.event('alarm','')
  await turn()
}
assert.equal(p.due,1000000)
await wake(p,999999)
assert.equal((await call({after:0})).done,true)
for(let i=1;i<=61;i++){
  assert.equal(p.due,i*1000000)
  await wake(p)
}
assert.equal((await call({after:0})).seq,2)
assert.equal((await call({after:61})).done,true)
console.log('PASS stale wakeup, 61 ticks and one minute retained')

// Existing summary providers represented by fixed outputs so no DB is needed.
for(const [id,state] of Object.entries({tasks:{total:3,done:2},notebook:{total:1,pending:0}})){
  boot({...pulse,id,exports:{summary:{args:'null',result:'string'}},
    service:'return ()=>({methods:{summary:()=>'+JSON.stringify(JSON.stringify(state))+'}})'})
}
await turn()
const w=boot(web)
await turn()
assert.ok(w.a.ready,w.trace.join('\n'))
assert.deepEqual(manager.discover(w.a)['pulse.next'],pulse.exports.next)
const before=p.a.profile.completed
w.event('GET /','')
w.event('GET /samples','')
w.event('GET /missing','')
await turn()
assert.deepEqual(w.replies,[
  [200,{id:'web',version:web.version,state:{tasks:{total:3,done:2},notebook:{total:1,pending:0}}}],
  [200,{samples:[2,3,4].map(seq=>({seq,us:seq*1000000,done:false}))}],
  [404,{}]
])
assert.equal(p.a.profile.completed-before,3)
console.log('PASS serialized summary, three pulls, no prefetch and exact routing')

const probe={...pulse,id:'probe',exports:{},service:`return ({on,after,emit,get})=>{
  if(get)throw Error('unexpected network grant')
  const off=on('event',()=>trace.push('removed'))
  off()
  on('event',x=>trace.push(x))
  after(10,()=>emit('event','old'))
  after(1,()=>emit('event','cancelled'))()
  after(2,()=>emit('event','first'))
  return {background(){trace.push('background')}}
}`}
const r=boot(probe)
await turn()
assert.ok(r.a.ready,r.trace.join('\n'))
r.trace.length=0
const start=now
await wake(r)
assert.deepEqual(r.trace,['background'])
assert.equal(r.due,start+2000)
await wake(r)
assert.deepEqual(r.trace,['background','first'])
const pkg={...probe,version:2,service:"return ({after})=>{after(1,()=>trace.push('new'));return {}}"}
await manager.dispatch(r.a,{op:'prepare',pkg})
await wake(r,start+5000)
assert.deepEqual(r.trace,['background','first'])
await manager.dispatch(r.a,{op:'activate'})
await wake(r)
await wake(r,start+10000)
assert.deepEqual(r.trace,['background','first','new'])
console.log('PASS background coexistence, cancellation, listener removal, candidate and retired timers')

// A valid record with the same cursor would loop forever without the client check.
const stuck=boot({...pulse,id:'stuck',service:"return ()=>({methods:{next:()=>({seq:0,us:0,done:false})}})"})
await turn()
const reader=boot({...web,id:'reader',imports:['stuck.next'],service:`return ({get,worker})=>{
  get('/test',async()=>{
    try{
      for await(const row of worker('stuck').stream('next'))return row
    }catch(e){return {error:e.message}}
  })
  return {snapshot(){return {}}}
}`})
await turn()
reader.event('GET /test','')
await turn()
assert.equal(stuck.a.profile.completed,1)
assert.deepEqual(reader.replies,[[200,{error:'cursor did not advance'}]])

// Ask for the first integral millisecond beyond (initial wake + retry + uint32).
const delay=Math.ceil((1+1000000+0xffffffff)/1000)
const long=boot({...probe,id:'long',service:`return ({after})=>{
  after(${delay},()=>trace.push('long delay'))
  let pending=true
  return {background(){
    if(pending){pending=false;throw Error('indexer down')}
    trace.push('retried')
  }}
}`})
await turn()
long.trace.length=0
const epoch=now
await wake(long)
assert.equal(long.due,now+1000000)
await wake(long)
assert.equal(long.due-now,0xffffffff)
await wake(long)
assert.equal(long.due,epoch+delay*1000)
await wake(long)
assert.deepEqual(long.trace,['Background deferred indexer down','retried','long delay'])
console.log('PASS stagnant cursor, Notebook-style retry and a delay exceeding uint32 microseconds')

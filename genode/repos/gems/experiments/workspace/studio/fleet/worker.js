let epoch,active,prepared,generation=0,instance=0,work,release
function control(data){
  return new Promise((resolve,reject)=>{
    if(release||!host('control',0,JSON.stringify({...data,epoch})))return reject(Error('control busy'))
    release=resolve
  })
}
function port(topic,r){
  if(topic==='control'){
    const done=release
    release=null
    done(r)
  }else{
    const job=work.then(()=>execute(r))
    work=job.then(value=>wait({value,token:r.token}),e=>wait({error:e.message,token:r.token}))
  }
}
function wait(response={}){
  if(!host('inbox',0,JSON.stringify({op:'wait',epoch,...response})))
    host('inbox',0,JSON.stringify({op:'wait',epoch,token:response.token,error:'result size'}))
}
async function query(sql,values={},init=false){
  const r=await call({op:'sdk',sql,args:JSON.stringify(values),init})
  if(r.error)throw Error(r.error)
  return r.value
}
async function rpc(id,method,args){
  const r=await control({op:'call',id,method,args})
  if(r.error)throw Error(r.error)
  return r.value
}
async function value(promise){
  const r=await promise
  if(r.error)throw Error(r.error)
  return r.value
}
// A worker has one native Timer signal. Each release owns its pending callbacks
// so a candidate can register work before it is eligible to receive a wakeup.
const now=()=>host('time',0,'')
function system(network){
  const timers=new Set(),listeners=new Map(),routes=new Map()
  function arm(){
    if(active?.system!==owner||!timers.size)return
    let first=Infinity
    for(const task of timers)first=Math.min(first,task.at)
    // Agent::send accepts a uint32 delay. Recheck the deadline after longer waits.
    host('alarm',Math.max(1,Math.min(0xffffffff,first-now())),'')
  }
  function after(ms,run){
    const at=now()+Math.ceil(ms*1000)
    if(ms<0||!Number.isSafeInteger(at))throw Error('invalid delay')
    const task={at,run}
    timers.add(task)
    arm()
    return ()=>{timers.delete(task)}
  }
  async function wake(){
    const stamp=now()
    const due=Array.from(timers).filter(t=>t.at<=stamp).sort((a,b)=>a.at-b.at)
    for(const task of due){
      if(!timers.delete(task))continue
      try{await task.run()}catch(e){log('Timer failed '+e.message)}
    }
    arm()
  }
  function on(name,listener){
    if(!listeners.has(name))listeners.set(name,new Set())
    const handlers=listeners.get(name)
    handlers.add(listener)
    return ()=>{
      if(handlers.delete(listener)&&!handlers.size)listeners.delete(name)
    }
  }
  function emit(name,value){
    const handlers=listeners.get(name)
    if(handlers)for(const listener of Array.from(handlers))listener(value)
  }
  const api={now,after,on,emit,worker}
  if(network)api.get=(path,handler)=>{
    const key='GET '+path
    if(path==='/'||routes.has(key))throw Error('duplicate route')
    routes.set(key,handler)
  }
  const owner={api,arm,wake,routes}
  return owner
}
function worker(id){
  const call=(method,args)=>rpc(id,method,args)
  async function* stream(method,after=0){
    for(;;){
      const row=await call(method,{after})
      if(row.done)return
      if(!Number.isSafeInteger(row.seq)||row.seq<=after)throw Error('cursor did not advance')
      after=row.seq
      yield row
    }
  }
  return {call,stream}
}
function background(){
  work=work.then(()=>active.system.wake())
}
function schedule(delay=0){
  if(!active.service.background)return
  active.cancelBackground?.()
  active.cancelBackground=active.system.api.after(delay,async()=>{
    try{
      if(await active.service.background())schedule()
    }catch(e){
      log('Background deferred '+e.message)
      schedule(1000) // align retry with Monitor's one-second observation period
    }
  })
}
async function prepare(pkg,boot){
  if(boot&&pkg.database==='private')await query(pkg.schema,{},true)
  const owner=system(pkg.network)
  const api={...owner.api,rpc,discover:()=>control({op:'discover'}),log:message=>control({op:'log',message})}
  if(pkg.database==='private')api.query=query
  if(['files','notebook'].includes(pkg.id)){
    api.readFile=name=>value(call({op:'readfile',name}))
    api.writeFile=(name,body,expected)=>value(call({op:'writefile',name,body,expected}))
  }
  if(pkg.id==='files')api.list=path=>value(call({op:'listdir',path}))
  if(pkg.id==='monitor'||pkg.id==='console')api.observe=()=>value(control({op:'observe'}))
  if(pkg.id==='console')api.deploy=async(id,version)=>{
    const r=await control({op:'deploy',id,version})
    if(r.error)throw Error(r.error)
    return r.version
  }
  if(pkg.id==='console')api.project=(op,fields)=>value(control({op:'project',action:op,...fields}))
  if(['relay','relay_preview','relay_task'].includes(pkg.id))
    api.compute=data=>value(control({op:'compute',data}))
  if(pkg.origin==='dashboard')api.metrics=pkg.metrics
  if(pkg.id==='relay')api.desktop=data=>value(control({op:'desktop',data}))
  if(pkg.id==='vault')api.transport=data=>value(control({op:'inference',data}))
  if(pkg.id==='desktop_notes')api.badge=n=>control({op:'badge',n})
  const service=new Function(pkg.service)()(api)
  for(const name of Object.keys(pkg.exports))
    if(!Object.hasOwn(service.methods||{},name)||typeof service.methods[name]!=='function')throw Error('missing method')
  if(pkg.window||pkg.network)await service.snapshot()
  return {pkg,service,system:owner,api}
}
async function initialize(){
  const r=await control({op:'boot'})
  if(!r.pkg)throw Error('worker bootstrap')
  epoch=instance=r.epoch
  if(r.pkg.id==='relay_task')delete globalThis.host
  active=await prepare(r.pkg,true)
  active.system.arm()
  log('Fleet worker '+active.pkg.id+' epoch='+epoch)
  wait()
  schedule()
}
function start(){return work=initialize()}
function changed(){host('changed',++generation,'')}
async function execute(r){
  if(r.op==='exit')return host('exit',0,'')
  if(r.op==='prepare'){prepared=await prepare(r.pkg,false);return true}
  if(r.op==='activate'){
    if(!prepared)throw Error('missing candidate')
    active=prepared
    active.system.arm()
    prepared=null
    instance++
    schedule()
    changed()
    return true
  }
  if(r.op!=='call'||!Object.hasOwn(active.pkg.exports,r.method))throw Error('unknown export')
  const result=await active.service.methods[r.method](r.args)
  schedule()
  if(active.pkg.window)changed()
  return result
}
async function view(r){
  const {pkg,service}=active
  const {id,title,version,view,css,html}=pkg
  if(r.op==='relay'){
    try{
      if(id==='relay_preview'&&r.target==='compute')return {value:await active.api.compute(r.payload)}
      if(id==='desktop_notes'&&r.target==='notes')return {value:await service.notes(r.payload)}
      if(id==='relay')return {value:await service.relay(r.target,r.payload)}
      return {error:'document grant'}
    }catch(e){return {error:e.message}}
  }
  if(r.op==='act'){
    if(r.instance!==instance)return {error:'stale instance'}
    if(!Object.hasOwn(service.actions,r.method))return {error:'unknown action'}
    await service.actions[r.method](r.args)
    schedule()
    changed()
  }else if(r.op!=='read')return {error:'unsupported'}
  return {independent:true,choices:[],id,title,version,view,css,html,instance,generation,state:await service.snapshot()}
}
function enqueue(job){
  const next=work.then(job)
  work=next.catch(()=>{})
  return next
}
function handle(r){return enqueue(()=>view(r))}
function serve(route){
  return enqueue(async()=>{
    const {pkg,service,system}=active
    if(route==='GET /'){
      const state=await service.snapshot()
      return host('http',200,JSON.stringify({id:pkg.id,version:pkg.version,state}))
    }
    const handler=system.routes.get(route)
    if(!handler)return host('http',404,'{}')
    host('http',200,JSON.stringify(await handler()))
  })
}

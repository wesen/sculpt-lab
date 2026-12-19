// Administrative changes serialize on catalogQueue. Worker replies must still
// run while a command waits for a provider or a reload acknowledgement.
const running=new Map(), installed=new Map(), logs=new Map(), staged=new Map()
let serial=0,jobSequence=0,catalogQueue
const now=()=>host('time',0,'')
function note(id,message){
  const line=now()+' '+message
  const rows=logs.get(id)||[]
  rows.push(line)
  while(JSON.stringify(rows).length>4096)rows.shift()
  logs.set(id,rows)
  log('Fleet '+id+' '+message)
}
async function db(sql,values={},init=false){
  const r=await call({op:'sdk',sql,args:JSON.stringify(values),init})
  if(r.error)throw Error(r.error)
  return r.value
}
async function restore(){
  await db('CREATE TABLE IF NOT EXISTS fleet(id TEXT PRIMARY KEY,package TEXT NOT NULL);',{},true)
  const names=await db("SELECT json_group_array(id) FROM fleet")
  for(const id of names){
    const p=await db("SELECT package FROM fleet WHERE id=json_extract(?1,'$.id')",{id})
    check(p)
    installed.set(id,p)
  }
  log('Fleet ready packages='+names.length)
}
function start(){
  host('graph',0,graph([]))
  return catalogQueue=restore()
}
function describe(p){
  const a=running.get(p.id)
  return {id:p.id,title:p.title,version:p.version,epoch:a?.epoch||0,
    state:!a?'stopped':a.ready?'ready':'starting',window:p.window}
}
function inspect(p){
  return {...describe(p),resources:p.resources,network:p.network,database:p.database,
    imports:p.imports,exports:p.exports,report:host('state',0,'')}
}
function instance(pkg){
  return {pkg,epoch:++serial,ready:false,wait:null,job:null,profile:{completed:0,failed:0,totalUs:0,lastUs:0}}
}
function retire(a){
  if(!a)return
  if(a.job)a.job.reject(Error('provider retired'))
  note(a.pkg.id,'retired epoch='+a.epoch)
}
function lifecycle(op,p){
  const old=running.get(p.id)
  if(op==='start'?!!old:!old)throw Error('lifecycle')
  const desired=new Map(running)
  if(op==='stop')desired.delete(p.id)
  else desired.set(p.id,instance(p))
  const text=graph(desired.values())
  if(!host('graph',0,text))throw Error('graph size')
  retire(old)
  if(op==='stop')running.delete(p.id)
  else running.set(p.id,desired.get(p.id))
  note(p.id,op+' epoch='+(running.get(p.id)?.epoch||0))
  return describe(p)
}
function discover(a){
  const result={}
  for(const name of a.pkg.imports){
    const [id,method]=name.split('.'),provider=running.get(id)
    if(provider?.ready&&Object.hasOwn(provider.pkg.exports,method))result[name]=provider.pkg.exports[method]
  }
  return result
}
function dispatch(a,command){
  if(!a?.ready||!a.wait)throw Error('provider unavailable')
  const resolve=a.wait
  a.wait=null
  return new Promise((ok,reject)=>{
    a.job={ok,reject,time:now(),op:command.op,token:++jobSequence}
    resolve({...command,token:jobSequence})
  })
}
async function invoke(caller,id,method,args){
  const a=running.get(id)
  if(!validName(id)||!validName(method)||caller&&!caller.pkg.imports.includes(id+'.'+method))throw Error('grant')
  if(a?.updating)throw Error('updating')
  if(!a?.ready||!Object.hasOwn(a.pkg.exports,method))throw Error('unknown export')
  const sig=a.pkg.exports[method]
  if(!scalar(sig.args,args))throw Error('argument type')
  const result=await dispatch(a,{op:'call',method,args})
  if(!scalar(sig.result,result))throw Error('result type')
  return result
}
function receive(a,r){
  if(a.wait)throw Error('duplicate receive')
  if(a.job){
    const j=a.job
    if(r.token!==j.token)throw Error('job token')
    a.job=null
    if(j.op==='call'){
      const p=a.profile
      p.lastUs=now()-j.time
      p.totalUs+=p.lastUs
      if(r.error)p.failed++
      else p.completed++
      note(a.pkg.id,'rpc '+(r.error||'ok')+' us='+p.lastUs)
    }
    if(r.error)j.reject(Error(r.error))
    else j.ok(r.value)
  }
  if(!a.ready)note(a.pkg.id,'ready epoch='+a.epoch)
  a.ready=true
  return new Promise(resolve=>{a.wait=resolve})
}
function observation(detail){
  const apps=Array.from(installed.values(),p=>{
    const a=running.get(p.id)
    const entry={...describe(p),profile:a?.profile}
    if(!detail)return entry
    return {...entry,imports:p.imports,exports:Object.keys(p.exports),candidate:staged.get(p.id)?.version,
      logs:logs.get(p.id)?.slice(-4)||[]}
  })
  return {apps,at:now(),report:host('state',0,'')}
}
async function handle(r,token){
  const source=host('source',token,'')
  const label=/^fleet -> ([a-z][a-z0-9_]*) -> control$/.exec(source)
  const a=label&&running.get(label[1])
  if(!a)throw Error('worker route')
  if(r.op==='boot')return {pkg:a.pkg,epoch:a.epoch}
  if(r.epoch!==a.epoch)throw Error('retired worker')
  if(r.op==='wait')return receive(a,r)
  // These are reserved operator-installed identities, bound by init's session labels.
  if(r.op==='observe'&&['monitor','console'].includes(a.pkg.id))
    return {value:observation(a.pkg.id==='console')}
  if(r.op==='deploy'&&a.pkg.id==='console')
    return manage({op:'apply',id:r.id,version:r.version})
  if(r.op==='discover')return discover(a)
  if(r.op==='log'){note(a.pkg.id,String(r.message).slice(0,512));return {}}
  if(r.op==='call'){
    try{return {value:await invoke(a,r.id,r.method,r.args)}}
    catch(e){return {error:e.message}}
  }
  throw Error('worker command')
}
async function command(r){
  if(r.op==='list')return Array.from(installed.values(),describe)
  if(r.op==='apply'){
    const candidate=staged.get(r.id)
    if(!candidate||candidate.version!==r.version||r.id==='console')throw Error('candidate unavailable')
    return command({op:'reload',package:candidate})
  }
  if(['install','stage','reload'].includes(r.op)){
    const p=r.package
    check(p)
    graph([{pkg:p,epoch:1}])
    const old=installed.get(p.id),a=running.get(p.id)
    if(r.op==='install'){
      if(old)throw Error('already installed')
      await db("INSERT INTO fleet VALUES(json_extract(?1,'$.id'),?1) RETURNING 1",p)
    }else{
      if(!old||p.version<=old.version||permissions(old)!==permissions(p))throw Error('incompatible replacement')
      if(!a?.ready)throw Error('not ready')
      if(r.op==='stage'){
        if(p.id==='console')throw Error('use operator reload for console')
        staged.set(p.id,p)
        note(p.id,'staged version='+p.version)
        return {id:p.id,version:p.version}
      }
      a.updating=true
      try{
        await dispatch(a,{op:'prepare',pkg:p})
        await db("UPDATE fleet SET package=?1 WHERE id=json_extract(?1,'$.id') RETURNING 1",p)
        await dispatch(a,{op:'activate'})
        a.pkg=p
        staged.delete(p.id)
      }finally{a.updating=false}
    }
    installed.set(p.id,p)
    note(p.id,r.op+' version='+p.version)
    return describe(p)
  }
  const p=installed.get(r.id),a=running.get(r.id)
  if(!p)throw Error('unknown application')
  if(['start','stop','restart'].includes(r.op))return lifecycle(r.op,p)
  if(r.op==='inspect')return inspect(p)
  if(r.op==='logs')return logs.get(p.id)||[]
  if(!a?.ready)throw Error('not ready')
  if(r.op==='profile')return a.profile
  if(r.op==='discover')return discover(a)
  if(r.op==='call')return {value:await invoke(null,r.id,r.method,r.args)}
  throw Error('command')
}
function manage(r){
  const result=catalogQueue.then(()=>command(r)).catch(e=>{log('Fleet error '+e.message);return {error:e.message}})
  // A stalled RPC must not hold up an operator stop or restart.
  if(['install','stage','apply','reload'].includes(r.op))catalogQueue=result
  return result
}

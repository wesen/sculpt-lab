// Administrative changes serialize on catalogQueue. Worker replies must still
// run while a command waits for a provider or a reload acknowledgement.
const running=new Map(), installed=new Map(), logs=new Map(), staged=new Map()
let serial=0,jobSequence=0,catalogQueue
const now=()=>host('time',0,'')
const events=[]
let catalogGeneration=0
function notifyAtlas(){host('changed',++catalogGeneration,'')}
let settings={theme:'sage',restore:false,layout:[],apps:[]}
function plan(p){
  const order=new Map(),visiting=new Set()
  function visit(pkg){
    if(order.has(pkg.id))return
    if(visiting.has(pkg.id))throw Error('dependency cycle '+pkg.id)
    visiting.add(pkg.id)
    for(const grant of pkg.imports){
      if(pkg.optional?.includes(grant))continue
      const [id,method]=grant.split('.'),provider=installed.get(id)
      if(!provider||!Object.hasOwn(provider.exports,method))throw Error('missing '+grant)
      visit(provider)
    }
    visiting.delete(pkg.id)
    order.set(pkg.id,pkg)
  }
  visit(p)
  const desired=new Map(running)
  for(const [id,pkg] of order)if(!desired.has(id))desired.set(id,{pkg,epoch:serial+order.size})
  graph(desired.values())
  return order.values()
}
async function launch(p,restart=false){
  for(const pkg of plan(p)){
    if(pkg===p&&restart)lifecycle('restart',p)
    else if(!running.has(pkg.id))lifecycle('start',pkg)
    const a=running.get(pkg.id)
    if(pkg!==p&&!a.ready)await new Promise((ok,reject)=>a.listeners.push({ok,reject}))
  }
  return describe(p)
}
function supervise(report){
  for(const line of report.split('\n')){
    const name=/\+ child ([a-z][a-z0-9_]*) /.exec(line)?.[1]
    const version=/\bversion: (\d+)/.exec(line)?.[1]
    if(!name||!line.includes('exited:'))continue
    const id=name.replace(/_ui$/,''),a=running.get(id)
    if(!a||a.epoch!==Number(version))continue
    note(id,'exit '+name+' epoch='+version)
    if(ephemeral(id)){lifecycle('stop',a.pkg);continue}
    // One automatic recovery per manual launch, including the companion window.
    lifecycle(a.recovered?'stop':'restart',a.pkg)
    if(!a.recovered)running.get(id).recovered=true
  }
}
function summary(p){
  return {...describe(p),badge:running.get(p.id)?.badge||0,network:p.network,database:p.database,imports:p.imports,resources:p.resources}
}
function snapshot(){
  return {apps:Array.from(installed.values(),summary),pending:Array.from(staged.values(),summary),events,settings}
}
async function desktop(r){
  const {action,id,version}=r
  if(action==='quick'){
    const notes=installed.get('desktop_notes')
    if(!notes)throw Error('install Desktop Notes')
    await launch(notes)
    const a=running.get(notes.id)
    if(!a.ready)await new Promise((ok,reject)=>a.listeners.push({ok,reject}))
    await invoke(null,notes.id,'quick',null)
  }else if(action==='save'){
    if(!['sage','slate'].includes(r.theme)||!Array.isArray(r.layout))throw Error('settings')
    const layout=r.layout.filter(w=>installed.get(w.id)?.window&&Number.isFinite(w.x)&&Number.isFinite(w.y))
      .map(({id,x,y,hidden})=>({id,x,y,hidden:!!hidden}))
    const next={layout,restore:!!r.restore,theme:r.theme,apps:[...running.keys()]}
    await db("INSERT OR REPLACE INTO desktop VALUES(1,?1) RETURNING 1",next)
    settings=next
    note('Atlas','session saved')
  }else if(['start','restart','stop','uninstall','apply','decline'].includes(action)){
    await command({op:action,id,version})
  }
  return snapshot()
}
function note(id,message){
  const line=now()+' '+message
  const rows=logs.get(id)||[]
  rows.push(line)
  while(JSON.stringify(rows).length>4096)rows.shift()
  logs.set(id,rows)
  if(!message.startsWith('rpc ')){
    events.unshift(id+' · '+message)
    while(JSON.stringify(events).length>4096)events.pop()
  }
  if(/^(install|uninstalled|start|ready|retired|staged|pending installation|declined|reload)\b/.test(message))notifyAtlas()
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
  await db("CREATE TABLE IF NOT EXISTS desktop(id INTEGER PRIMARY KEY,settings TEXT NOT NULL)",{},true)
  settings=await db("SELECT COALESCE((SELECT settings FROM desktop WHERE id=1),'null')")||settings
  if(settings.restore)for(const id of settings.apps){
    const p=installed.get(id)
    if(p&&!running.has(id))launch(p).catch(e=>note(id,'restore '+e.message))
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
  return {pkg,listeners:[],epoch:++serial,ready:false,wait:null,job:null,profile:{completed:0,failed:0,totalUs:0,lastUs:0}}
}
function retire(a){
  if(!a)return
  for(const listener of a.listeners)listener.reject(Error('provider retired'))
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
  if(typeof computeRetire==='function')computeRetire(old)
  if(old&&p.id==='vault')disconnectVault()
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
  if(id==='vault'&&caller&&(caller.pkg.id!=='relay'||method!=='run'))throw Error('vault grant')
  if(a?.updating)throw Error('updating')
  if(!a?.ready||!Object.hasOwn(a.pkg.exports,method))throw Error('unknown export')
  const sig=a.pkg.exports[method]
  if(!matches(sig.args,args))throw Error('argument type')
  const result=await dispatch(a,{op:'call',method,args})
  if(!matches(sig.result,result))throw Error('result type')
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
  for(const listener of a.listeners.splice(0))listener.ok()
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
  if(source==='shell -> desktop'&&r.op==='desktop')return manage(r)
  const label=/^fleet -> ([a-z][a-z0-9_]*) -> control$/.exec(source)
  const a=label&&running.get(label[1])
  if(!a)throw Error('worker route')
  if(r.op==='boot')return {pkg:a.pkg,epoch:a.epoch}
  if(r.epoch!==a.epoch)throw Error('retired worker')
  if(r.op==='wait')return receive(a,r)
  // These are reserved operator-installed identities, bound by init's session labels.
  if(r.op==='badge'&&a.pkg.id==='desktop_notes'){
    if(!Number.isSafeInteger(r.n)||r.n<0)throw Error('badge')
    a.badge=r.n
    notifyAtlas()
    return {}
  }
  if(r.op==='inference'&&a.pkg.id==='vault')return inference(r.data)
  if(r.op==='compute'&&typeof compute==='function'&&(a.pkg.id==='relay'||ephemeral(a.pkg.id))){
    try{return {value:a.pkg.id==='relay'?compute(r.data):computeChild(a,r.data)}}
    catch(e){return {error:e.message}}
  }
  if(r.op==='desktop'&&a.pkg.id==='relay'&&typeof systemAction==='function'){
    try{return {value:await systemAction(a,r.data)}}
    catch(e){return {error:e.message}}
  }
  if(r.op==='observe'&&['monitor','console'].includes(a.pkg.id))
    return {value:observation(a.pkg.id==='console')}
  if(r.op==='project'&&a.pkg.id==='console'){
    const value=await manage(r)
    return value.error?value:{value}
  }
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
async function project({id,action,service,view}){
  if(!validName(id)||!id.startsWith('dev_')||id.endsWith('_ui'))throw Error('use a dev_ project ID')
  const old=installed.get(id)
  if(old&&old.origin!=='editor')throw Error('reserved application')
  if(action==='open'&&old)return {id,service:old.service,view:old.view}
  if(action==='restart'&&old)return lifecycle('restart',old)
  if(action!=='run')throw Error('unknown project')
  if(typeof service!=='string'||typeof view!=='string')throw Error('source required')
  const pkg={id,title:id.slice(4)||id,version:(old?.version||0)+1,origin:'editor',
    database:'none',schema:'',network:false,window:true,imports:[],exports:{},
    resources:{ram:64,caps:1024},html:'Local project / JavaScript',css:'',service,view}
  plan(pkg)
  const live=running.get(id)
  if(old&&!live){
    check(pkg)
    await db("UPDATE fleet SET package=?1 WHERE id=json_extract(?1,'$.id') RETURNING 1",pkg)
    installed.set(id,pkg)
    staged.delete(id)
    note(id,'saved version='+pkg.version)
  }else await command({op:old?'reload':'install',package:pkg})
  return live?describe(pkg):launch(pkg)
}
async function command(r){
  if(r.op==='project')return project(r)
  if(r.op==='desktop')return desktop(r)
  if(r.op==='decline'){
    if(staged.get(r.id)?.version!==r.version)throw Error('candidate unavailable')
    staged.delete(r.id)
    note(r.id,'declined version='+r.version)
    return {id:r.id}
  }
  if(r.op==='list')return Array.from(installed.values(),describe)
  if(r.op==='apply'){
    const candidate=staged.get(r.id)
    if(!candidate||candidate.version!==r.version||r.id==='console')throw Error('candidate unavailable')
    return command({op:installed.has(r.id)?'reload':'install',package:candidate})
  }
  if(['install','stage','reload'].includes(r.op)){
    const p=r.package
    if(ephemeral(p.id))throw Error('reserved worker')
    check(p)
    graph([{pkg:p,epoch:1}])
    const old=installed.get(p.id),a=running.get(p.id)
    if(r.op==='stage'&&staged.get(p.id)?.version===p.version)throw Error('decline pending version first')
    if(r.op==='stage'&&!old){
      if(p.id==='console')throw Error('install console via operator')
      staged.set(p.id,p)
      note(p.id,'pending installation')
      return {id:p.id,version:p.version}
    }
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
    staged.delete(p.id)
    note(p.id,r.op+' version='+p.version)
    return describe(p)
  }
  const p=installed.get(r.id),a=running.get(r.id)
  if(!p)throw Error('unknown application')
  if(r.op==='uninstall'){
    if(a)throw Error('stop first')
    for(const consumer of installed.values())
      if(consumer.imports.some(name=>name.startsWith(p.id+'.')))throw Error('required by '+consumer.id)
    await db("DELETE FROM fleet WHERE id=json_extract(?1,'$.id') RETURNING 1",{id:p.id})
    installed.delete(p.id)
    staged.delete(p.id)
    note(p.id,'uninstalled')
    return {id:p.id}
  }
  if(r.op==='start')return launch(p)
  if(r.op==='restart')return launch(p,true)
  if(r.op==='stop')return lifecycle(r.op,p)
  if(r.op==='inspect')return inspect(p)
  if(r.op==='logs')return logs.get(p.id)||[]
  if(!a?.ready)throw Error('not ready')
  if(r.op==='exit'){
    dispatch(a,{op:'exit'}).catch(()=>{})
    return describe(p)
  }
  if(r.op==='profile')return a.profile
  if(r.op==='discover')return discover(a)
  if(r.op==='call')return {value:await invoke(null,r.id,r.method,r.args)}
  throw Error('command')
}
function ephemeral(id){return id==='relay_task'||id==='relay_preview'}

// There is one control request per worker. Only the operator can supply the
// answer. Its frame is unsolicited, distinct from an ordinary CLI reply.
let bridgeSerial=0, pendingInference
function inference(data){
  if(pendingInference)return {error:'transport busy'}
  return new Promise(resolve=>{
    const id=++bridgeSerial
    pendingInference={id,resolve}
    host('ack',0,JSON.stringify({inference:id,data}))
  })
}
function bridgeReply({id,value}){
  if(pendingInference&&pendingInference.id===id){
    pendingInference.resolve({value})
    pendingInference=undefined
  }
}
function disconnectVault(){
  pendingInference?.resolve({error:'vault retired'})
  pendingInference=undefined
  host('ack',0,JSON.stringify({inference:++bridgeSerial,data:{op:'lock'}}))
}
function manage(r){
  const result=catalogQueue.then(()=>command(r)).catch(e=>{log('Fleet error '+e.message);return {error:e.message}})
  // A stalled RPC must not hold up an operator stop or restart.
  if(['install','stage','apply','reload','uninstall','project'].includes(r.op)||
    r.op==='desktop'&&['save','apply','uninstall'].includes(r.action))catalogQueue=result
  return result
}

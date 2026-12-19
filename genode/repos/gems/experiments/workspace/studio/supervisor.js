// Only locally built packages are trusted. No source or SQL comes from a UI.
const initial=/* initial */
let active, instance=0, generation=0, reads=0, writes=0
function database(name){
  return async(sql,values={},init=false)=>{
    const reply=await call({op:'sdk',name,sql,args:JSON.stringify(values),init})
    if(reply.error)throw Error(reply.error)
    return reply.value
  }
}
function prepare(pkg){
  const query=database(pkg.id)
  const factory=new Function(pkg.service)()
  const service=factory({query})
  if(typeof service.snapshot!=='function')throw Error('missing snapshot')
  return {pkg,service}
}
async function launch(pkg){
  const next=prepare(pkg)
  await database(pkg.id)(pkg.schema,{},true)
  activate(next)
}
function activate(next){
  active=next
  const {pkg}=next
  instance++
  log('Studio launched '+pkg.id+' version='+pkg.version+' instance='+instance)
}
const catalog=database('_studio')
let choices=[]
function validate(pkg){
  if(!pkg||!/^[a-z][a-z0-9_]{0,31}$/.test(pkg.id)||pkg.database!=='private'||
     !Number.isSafeInteger(pkg.version)||pkg.version<1||
     !['service','view','html','css','schema','title'].every(k=>typeof pkg[k]==='string')||
     !pkg.title.trim()||pkg.title.length>48)throw Error('invalid manifest')
  // Trusted package code comes from the operator channel only.
  new Function('React',pkg.view)
  if(typeof new Function(pkg.service)()!=='function')throw Error('service factory')
}
async function lookup(id){
  return catalog("SELECT package FROM apps WHERE id=json_extract(?1,'$.id')",{id})
}
async function list(){
  choices=await catalog(`SELECT json_group_array(json_object('id',id,'title',json_extract(package,'$.title')))
    FROM (SELECT * FROM apps ORDER BY id)`)
}
async function install(pkg){
  validate(pkg)
  await catalog(`INSERT INTO apps(id,package) VALUES(json_extract(?1,'$.id'),?1)`,pkg)
  await list()
}
async function reload(pkg){
  validate(pkg)
  if(pkg.id!==active.pkg.id||pkg.version<=active.pkg.version)
    throw Error('expected a newer version of the active package')
  if(pkg.schema!==active.pkg.schema)throw Error('schema change requires migration')
  const next=prepare(pkg)
  // The trusted package contract requires a read-only snapshot.
  await next.service.snapshot()
  await catalog("UPDATE apps SET package=?1 WHERE id=json_extract(?1,'$.id') RETURNING 1",pkg)
  choices=choices.map(item=>item.id===pkg.id?{id:pkg.id,title:pkg.title}:item)
  activate(next)
}
function publish(){host('changed',++generation,'')}
function manage(command){
  return serialize(async()=>{
    const pkg=command.package
    if(command.op==='install')await install(pkg)
    else if(command.op==='reload')await reload(pkg)
    else throw Error('operator command')
    publish()
    log('Studio '+command.op+' '+pkg.id+' version='+pkg.version)
    return {installed:pkg.id,version:pkg.version}
  })
}
async function restore(){
  await catalog('CREATE TABLE IF NOT EXISTS apps(id TEXT PRIMARY KEY,package TEXT NOT NULL);',{},true)
  let seed=await lookup(initial.id)
  if(!seed){await install(initial);seed=initial}
  else await list()
  await launch(seed)
}
let queue
function start(){return queue=restore()}
function serialize(fn){
  const task=queue.then(fn)
  queue=task.catch(e=>log('Studio request: '+e.message))
  return task
}
async function snapshot(){
  const {id,title,version,html,css,view}=active.pkg
  reads++
  return {choices,id,title,version,instance,generation,html,css,view,state:await active.service.snapshot()}
}
function handle(request){
  return serialize(async()=>{
    if(request.op==='stats')return {reads,writes,generation,instance}
    if(request.op==='read')return snapshot()
    if(request.instance!==instance)return {error:'stale instance'}
    if(request.op==='launch'||request.op==='restart'){
      const pkg=request.op==='restart'?active.pkg:await lookup(request.id)
      if(!pkg)return {error:'unknown package'}
      await launch(pkg)
      publish()
      return snapshot()
    }
    const methods=active.service.actions
    if(request.op!=='act'||typeof request.method!=='string'||!Object.hasOwn(methods,request.method))
      return {error:'unknown action'}
    await methods[request.method](request.args)
    writes++
    publish()
    return snapshot()
  })
}

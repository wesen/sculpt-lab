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
async function launch(pkg){
  const query=database(pkg.id)
  const factory=new Function(pkg.service)()
  const service=factory({query})
  if(typeof service.snapshot!=='function')throw Error('missing snapshot')
  await query(pkg.schema,{},true)
  active={pkg,service}
  instance++
  log('Studio launched '+pkg.id+' version='+pkg.version+' instance='+instance)
}
let queue
function start(){return queue=launch(initial)}
function serialize(fn){
  const task=queue.then(fn)
  queue=task.catch(e=>log('Studio request: '+e.message))
  return task
}
async function snapshot(){
  const {id,title,version,html,css,view}=active.pkg
  reads++
  return {id,title,version,instance,generation,html,css,view,state:await active.service.snapshot()}
}
function handle(request){
  return serialize(async()=>{
    if(request.op==='stats')return {reads,writes,generation,instance}
    if(request.op==='read')return snapshot()
    if(request.instance!==instance)return {error:'stale instance'}
    const methods=active.service.actions
    if(request.op!=='act'||typeof request.method!=='string'||!Object.hasOwn(methods,request.method))
      return {error:'unknown action'}
    await methods[request.method](request.args)
    writes++
    host('changed',++generation,'')
    return snapshot()
  })
}

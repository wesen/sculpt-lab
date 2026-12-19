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
function background(){
  work=work.then(async()=>{
    if(!active.service.background)return
    try{
      if(await active.service.background())host('alarm',1,'')
    }catch(e){
      log('Background deferred '+e.message)
      host('alarm',1000000,'') // align retry with Monitor's one-second observation period
    }
  })
}
function schedule(){
  if(active.service.background)host('alarm',1,'')
}
async function prepare(pkg,boot){
  if(boot&&pkg.database==='private')await query(pkg.schema,{},true)
  const api={rpc,discover:()=>control({op:'discover'}),log:message=>control({op:'log',message})}
  if(pkg.database==='private')api.query=query
  if(pkg.id==='files')api.list=path=>value(call({op:'listdir',path}))
  if(pkg.id==='monitor'||pkg.id==='console')api.observe=()=>value(control({op:'observe'}))
  if(pkg.id==='console')api.deploy=async(id,version)=>{
    const r=await control({op:'deploy',id,version})
    if(r.error)throw Error(r.error)
    return r.version
  }
  const service=new Function(pkg.service)()(api)
  for(const name of Object.keys(pkg.exports))
    if(!Object.hasOwn(service.methods||{},name)||typeof service.methods[name]!=='function')throw Error('missing method')
  if(pkg.window||pkg.network)await service.snapshot()
  return {pkg,service}
}
async function initialize(){
  const r=await control({op:'boot'})
  if(!r.pkg)throw Error('worker bootstrap')
  epoch=instance=r.epoch
  active=await prepare(r.pkg,true)
  log('Fleet worker '+active.pkg.id+' epoch='+epoch)
  wait()
  schedule()
}
function start(){return work=initialize()}
function changed(){host('changed',++generation,'')}
async function execute(r){
  if(r.op==='prepare'){prepared=await prepare(r.pkg,false);return true}
  if(r.op==='activate'){
    if(!prepared)throw Error('missing candidate')
    active=prepared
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
  if(r.op==='act'){
    if(r.instance!==instance)return {error:'stale instance'}
    if(!Object.hasOwn(service.actions,r.method))return {error:'unknown action'}
    await service.actions[r.method](r.args)
    schedule()
    changed()
  }else if(r.op!=='read')return {error:'unsupported'}
  return {independent:true,choices:[],id,title,version,view,css,html,instance,generation,state:await service.snapshot()}
}
function handle(r){
  const next=work.then(()=>view(r))
  work=next.catch(()=>{})
  return next
}
async function serve(route){
  await work
  if(route!=='GET /')return host('http',404,'{}')
  const body=await handle({op:'read'})
  host('http',200,JSON.stringify({id:body.id,version:body.version,state:body.state}))
}

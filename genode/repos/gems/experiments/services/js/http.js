async function start(){ log('HTTP routes ready') }
const timings=[]
async function serve(route,body) {
  if(route==='GET /') return host('page',200,'')
  if(route==='GET /health') return host('http',200,'{"service":"notebook"}')
  let request
  if(route==='GET /api/notes') request={op:'list'}
  else if(route==='POST /api') request=JSON.parse(body)
  else return host('http',404,'{"error":"route"}')
  const before=host('time',0,'')
  const {traceId,...reply}=await call({...request,via:'http'})
  if(traceId) {
    timings.unshift({id:traceId,us:host('time',0,'')-before})
    if(timings.length>12)timings.pop()
  }
  if(reply.recent)for(const row of reply.recent){
    if(row.source==='HTTP')row.httpUs=timings.find(t=>t.id===row.id)?.us
  }
  host('http',reply.error==='conflict'?409:reply.error?400:200,JSON.stringify(reply))
}

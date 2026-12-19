async function start(){ log('HTTP routes ready') }
async function serve(route,body) {
  if(route==='GET /') return host('page',200,'')
  if(route==='GET /health') return host('http',200,'{"service":"notebook"}')
  let request
  if(route==='GET /api/notes') request={op:'list'}
  else if(route==='POST /api') request=JSON.parse(body)
  else return host('http',404,'{"error":"route"}')
  const reply=await call(request)
  host('http',reply.error==='conflict'?409:reply.error?400:200,JSON.stringify(reply))
}

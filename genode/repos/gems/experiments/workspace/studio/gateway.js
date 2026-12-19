async function start(){log('Studio gateway ready')}
async function serve(route,body){
  if(route==='GET /')return host('page',200,'')
  if(route==='GET /health')return host('http',200,'{"service":"studio"}')
  if(route!=='POST /api')return host('http',404,'{"error":"route"}')
  const request=JSON.parse(body)
  if(!['stats','read','act','launch','restart'].includes(request?.op))throw Error('command')
  const result=await call(request)
  host('http',result.error?400:200,JSON.stringify(result))
}

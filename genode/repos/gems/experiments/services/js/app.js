// Twelve completions cover two six-row views. No request values enter the history.
const depth=12
const recent=[]
const totals={ok:0,conflict:0,error:0}
let queue=Promise.resolve(),sequence=0,inspections=0
const now=()=>host('time',0,'')
async function start(){log('Notebook application ready')}
function handle(value) {
  if(value?.op==='inspect')return {recent,totals,inspections:++inspections,depth}
  const op=['create','save','list','search','get'].includes(value?.op)?value.op:'unknown'
  const source=value?.via==='http'?'HTTP':'Atlas'
  const id=++sequence, arrived=now()
  const work=queue.then(async()=>{
    const started=now()
    let reply
    try {reply=op==='unknown'?{error:'operation'}:await call(value)}
    catch {reply={error:'channel'}}
    const done=now()
    const status=reply.error==='conflict'?'conflict':reply.error?'error':'ok'
    totals[status]++
    const {storageUs,...result}=reply
    recent.unshift({id,source,op,status,queueUs:started-arrived,appUs:done-arrived,storageUs})
    if(recent.length>depth)recent.pop()
    return source==='HTTP'?{...result,traceId:id}:result
  })
  queue=work.catch(()=>{})
  return work
}

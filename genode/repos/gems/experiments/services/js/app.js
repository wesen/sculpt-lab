let queue=Promise.resolve()
async function start(){log('Notebook application ready')}
function handle(value) {
  if(!['create','save','list','search','get'].includes(value?.op)) return {error:'operation'}
  const work=queue.then(()=>call(value))
  queue=work.catch(()=>{})
  return work
}

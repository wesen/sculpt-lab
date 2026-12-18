async function start(role) {
  const data={role,body:'界'.repeat(4096)}
  const first=call(data)
  const overlap=await call({}).catch(e=>e.message)
  const result=await first
  const size=await call('x'.repeat(65536)).catch(e=>e.message)
  const again=await call({role})
  if (overlap!=='busy'||size!=='request size'||result.body!==data.body||
      result.role!==role||again.role!==role) throw Error('channel')
  log('CHANNEL PASS '+role+' utf8=12288 overlap=busy oversize=rejected reuse=yes')
}

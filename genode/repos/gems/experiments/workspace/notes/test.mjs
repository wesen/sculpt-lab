import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const source=await readFile('dist/notes/service.js','utf8')
function start(boot,record='') {
  const receive=(0,eval)(source)
  receive('boot',boot)
  const initial=receive('restore',record)
  assert.equal(initial[0],'state')
  assert.equal(JSON.parse(initial[1]).writer,'')
  return value=>receive('request',typeof value==='string'?value:JSON.stringify(value))
}
const bind={action:'attach',boot:'first',generation:'alpha'}
const save={...bind,action:'save',seq:1,baseRevision:0,body:'Café ✓'}
const submit=start('first')
assert.equal(submit(save),undefined)
submit(bind)
for(const bad of ['{','null',{...save,seq:0},{...save,baseRevision:-1},
  {...save,generation:'beta'},{...save,body:'🌿'.repeat(1024)}])
  assert.equal(submit(bad),undefined)
const [channel,record]=submit(save)
assert.equal(channel,'commit')
assert.equal(submit(save)[1],record)
const resumed=start('next',record)
assert.equal(resumed(save),undefined)
assert.equal(resumed(bind),undefined)
const next={...bind,boot:'next',generation:'beta'}
assert.equal(JSON.parse(resumed(next)[1]).body,save.body)
assert.equal(resumed({...save,boot:'next'}),undefined)
const conflict=JSON.parse(resumed({...save,boot:'next',generation:'beta'})[1])
assert.equal(conflict.rejection.error,'conflict')
const large={...save,boot:'next',generation:'beta',baseRevision:1,seq:2,body:'界'.repeat(1290)}
assert.equal(JSON.parse(resumed(large)[1]).rejection.error,'full')
for(const corrupt of ['null','{}','{',record.replace('"revision":1','"revision":-1')])
  assert.throws(()=>start('boot',corrupt))
console.log('PASS service bundle: restore, attach, duplicate, stale, conflict, UTF-8, corrupt snapshot')

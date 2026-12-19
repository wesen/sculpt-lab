// Drive production Fleet policy, manager and worker code with deterministic
// native events. Only use the local, trusted programs supplied by this test.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {runInNewContext} from 'node:vm'

export const base = resolve(process.argv[2],'repos/gems/experiments')
export const read = path => readFileSync(resolve(base,path),'utf8')
const studio = 'workspace/studio/'
const policy = read(studio + 'fleet/policy.js')
const manager = read(studio + 'fleet/manager.js')
const compute = read(studio + 'relay/compute-manager.js')
const worker = read('services/js/runtime.js').replace('/* application */',read(studio + 'fleet/worker.js'))

export function fixture() {
  let stamp = 0, alarm = 0, graph = ''
  const logs = [], labels = new Map([[1,'relay'], [2,'relay_task'], [3,'relay_preview']])
  function host(op,token,text) {
    if (op === 'time') return stamp
    if (op === 'changed') return true // Atlas catalog notification
    if (op === 'source') return 'fleet -> ' + labels.get(token) + ' -> control'
    if (op === 'graph') { graph = text; return true }
    if (op === 'alarm') { alarm = stamp + token; return true }
    throw Error('unexpected manager call ' + op)
  }
  const fleet = new Function('host','log','"use strict";\n' + [policy,manager,compute,
    'return {lifecycle,running,compute,computeChild,computePackage,command,handle,background,supervise}'].join('\n'))(host,line=>logs.push(line))
  const relay = {...fleet.computePackage('relay'),service:'return () => ({})'}
  const {epoch} = fleet.lifecycle('start',relay)
  async function send(data) {
    const r = await fleet.handle({op:'compute',data,epoch},1)
    if (r.error) throw Error(r.error)
    return r.value
  }
  async function launch(kind,input) {
    const {job,size} = await send({op:'begin',kind,length:input.length})
    for (let offset=0; offset<input.length; offset+=size)
      await send({op:'append',kind,job,offset,text:input.slice(offset,offset+size)})
    const child = await send({op:'start',kind,job})
    return {child,job}
  }
  function runTask() {
    let event
    function native(op,token,text) {
      if (op === 'time') return stamp
      if (op === 'alarm') {
        queueMicrotask(() => event('alarm',''))
      } else if (op === 'log') {
        logs.push(text)
      } else {
        assert.ok(op === 'control' || op === 'inbox',op)
        const item = JSON.parse(text)
        fleet.handle(item,2).then(reply=>event(op,JSON.stringify(reply)))
      }
      return true
    }
    event = runInNewContext(worker,{host:native})
    event('start','')
  }
  function advance(us) { stamp += us; fleet.background() }
  return {fleet,relay,send,launch,runTask,advance,logs,get graph(){return graph},get alarm(){return alarm}}
}

if (import.meta.main) {
  const f = fixture(), {fleet,send,launch,advance} = f
  for (const kind of ['task','preview']) {
    const pkg = fleet.computePackage('relay_'+kind)
    await assert.rejects(fleet.command({op:'install',package:pkg}),/reserved/)
  }
  const text = 'sentinel' + '\0'.repeat(4087) + '🧭' + 'x'.repeat(190000)
  const preview = await launch('preview',text)
  const {epoch} = preview.child
  const old = fleet.running.get('relay_preview')
  let input = ''
  for (;;) {
    const {value:part} = await fleet.handle({op:'compute',epoch,data:{op:'read',offset:input.length}},3)
    const frame = JSON.stringify(part)
    assert.ok(Buffer.byteLength(frame) < 32768)
    input += JSON.parse(frame).text
    if (part.done) break
  }
  assert.equal(input,text)
  assert.throws(()=>fleet.computeChild(old,{op:'result',text:'x',offset:0}),/grant/)
  const next = await launch('preview','second')
  assert.ok(next.child.epoch > epoch)
  assert.throws(()=>fleet.computeChild(old,{op:'read',offset:0}),/grant/)
  await assert.rejects(fleet.handle({op:'compute',epoch,data:{op:'read',offset:0}},3),/retired/)
  assert.equal(fleet.computeChild(fleet.running.get('relay_preview'),{op:'read',offset:0}).text,'second')
  await assert.rejects(send({op:'begin',kind:'preview',length:200001}),/200000/)
  const {job} = await send({op:'begin',kind:'task',length:5})
  await assert.rejects(send({op:'append',kind:'task',job,offset:1,text:'123'}),/piece/)
  await assert.rejects(send({op:'start',kind:'task',job}),/incomplete/)
  const task = await launch('task','sentinel')
  const deadlineUs = f.alarm
  assert.equal(deadlineUs,10000000)
  assert.match(f.graph,/\+ start relay_preview_ui /)
  const taskGraph = f.graph.split('+ start relay_task ')[1]
  assert.match(taskGraph,/label: control/)
  assert.doesNotMatch(taskGraph,/label: call|service Nic|service Gui/)
  assert.doesNotMatch(f.graph+JSON.stringify(f.logs),/sentinel/)
  advance(9999999)
  assert.equal(f.alarm,10000000)
  assert.deepEqual(await send({kind:'task',op:'poll',job:task.job,offset:0}),{pending:true})
  advance(1)
  await assert.rejects(send({kind:'task',op:'poll',job:task.job,offset:0}),/timed out/)
  assert.ok(!fleet.running.has('relay_task'))
  const retry = await launch('task','retry')
  await send({kind:'task',op:'cancel',job:task.job})
  assert.ok(fleet.running.has('relay_task'))
  await send({kind:'task',op:'cancel',job:retry.job})
  assert.ok(!fleet.running.has('relay_task'))
  const exited = await launch('task','failure')
  fleet.supervise('+ child relay_task | version: '+exited.child.epoch+' | exited: 1')
  assert.ok(!fleet.running.has('relay_task'))
  await launch('task','replacement')
  fleet.lifecycle('restart',f.relay)
  assert.deepEqual([...fleet.running.keys()],['relay'])
  assert.doesNotMatch(f.graph,/relay_task|relay_preview/)
  console.log(JSON.stringify({units:text.length,preview:[epoch,next.child.epoch],deadlineUs,checks:'routes, replacement, offsets, retirement, timer, cancellation, unexpected exit and owner restart'}))
}

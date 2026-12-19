// Loaded only in Fleet. Relay supplies data. Fleet chooses the service, routes,
// and quotas. No generated text is inserted into a manifest or the init graph.
const computePiece = 4096 // 32 KiB Relay budget, allowing eight bytes per string unit
const computeLimit = 1024 * 1024 // At most 2 MiB per UTF-16 buffer in the 64 MiB manager
const computeTimeout = 10000 * 1000 // Relay tools.js worker timeout in microseconds
let computeSerial = 0, expiredTask = 0
const uploads = new Map(), computations = new Map()

// Serialized as a trusted package factory. Only the disposable V8 process calls
// this function. It cannot depend on variables in the manager's scope.
function relayTask(api) {
  return {
    async background() {
      try {
        let input = ''
        for (;;) {
          const part = await api.compute({op:'read',offset:input.length})
          input += part.text
          if (part.done) break
        }
        const {prelude,code,env} = JSON.parse(input)
        let output
        const install = new Function('self','postMessage',
          '"use strict"; let onmessage;\n' + prelude + '\nreturn onmessage')
        const run = install({}, result => { output = JSON.stringify(result) })
        await run({data:{code,env}})
        const {size,limit} = await api.compute({op:'output'})
        if (output.length > limit) throw Error('result too large')
        for (let offset = 0; offset < output.length; offset += size) {
          // JSON.stringify escapes a lone surrogate. Reassembly precedes parsing.
          const text = output.slice(offset,offset + size)
          await api.compute({op:'result',offset,text,done:offset + text.length === output.length})
        }
      } catch (e) {
        // Never forward source text or unexpected exception messages to logs.
        await api.compute({op:'failed'}).catch(() => {})
      }
    }
  }
}

function computePackage(id) {
  const preview = id === 'relay_preview'
  return {
    id,title:preview ? 'Relay preview' : 'Relay task',version:1,window:preview,
    database:'none',network:false,imports:[],exports:{},schema:'',html:'',css:'',view:'',
    resources:{ram:64,caps:1024},
    service:preview ? 'return () => ({snapshot:()=>({})})' : 'return ' + relayTask.toString()
  }
}

function computeStop(id) {
  const child = running.get(id)
  if (child) lifecycle('stop',child.pkg)
  computations.delete(id)
}

// Called by lifecycle after publishing and updating the running map. Retiring
// an owner retires both jobs. Removing a child never restarts it.
function computeRetire(a) {
  if (!a) return
  if (a.pkg.id === 'relay') {
    uploads.clear()
    expiredTask = 0
    computeStop('relay_task')
    computeStop('relay_preview')
  } else if (computations.get(a.pkg.id)?.epoch === a.epoch) {
    computations.delete(a.pkg.id)
  }
}

function background() {
  const task = computations.get('relay_task')
  if (!task) return
  const delay = task.deadline - now()
  if (delay > 0) host('alarm',delay,'')
  else {
    computeStop('relay_task')
    expiredTask = task.job
  }
}

function appendCompute(job,key,r,limit) {
  if (r.offset !== job[key].length || typeof r.text !== 'string' ||
      !r.text.length || r.text.length > computePiece ||
      r.offset + r.text.length > limit) throw Error('invalid compute piece')
  job[key] += r.text
}

function computeRead(text,offset) {
  if (!Number.isInteger(offset) || offset < 0 || offset >= text.length) throw Error('compute offset')
  const part = text.slice(offset,offset + computePiece)
  return {text:part,done:offset + part.length === text.length}
}

// Called only after Fleet authenticated the current Relay worker.
function compute(r) {
  const {op,kind,job} = r
  if (kind !== 'task' && kind !== 'preview') throw Error('compute kind')
  const id = 'relay_' + kind, owner = running.get('relay').epoch
  const active = computations.get(id)
  if (op === 'stop' && kind === 'preview') {
    uploads.delete(id)
    computeStop(id)
    return {}
  }
  if (op === 'begin') {
    const limit = kind === 'preview' ? 200000 : computeLimit // Slop checkHtml
    if (!Number.isInteger(r.length) || r.length < 1 || r.length > limit)
      throw Error('Relay ' + kind + ' must fit in ' + limit + ' characters')
    if (kind === 'task' && active) throw Error('Relay task still running')
    const pending = {job:++computeSerial,owner,length:r.length,input:'',output:''}
    uploads.set(id,pending)
    return {job:pending.job,size:computePiece}
  }
  const pending = uploads.get(id)
  if (op === 'cancel') {
    if (pending && pending.job === job) uploads.delete(id)
    if (active && active.job === job) computeStop(id)
    return {}
  }
  if (op === 'poll' && kind === 'task') {
    if (expiredTask && expiredTask === job) throw Error('Relay task timed out after 10 s')
    if (!active || active.job !== job || active.owner !== owner) throw Error('Relay task exited')
    if (active.failed) {
      computeStop(id)
      throw Error('Relay task failed or result too large')
    }
    if (!active.done) return {pending:true}
    const part = computeRead(active.output,r.offset)
    if (part.done) computeStop(id)
    return part
  }
  if (!pending || pending.job !== job || pending.owner !== owner) throw Error('stale compute input')
  if (op === 'append') {
    appendCompute(pending,'input',r,pending.length)
    return {}
  }
  if (op !== 'start' || pending.input.length !== pending.length) throw Error('incomplete compute input')
  const pkg = computePackage(id)
  const child = lifecycle(active ? 'restart' : 'start',pkg)
  pending.epoch = child.epoch
  uploads.delete(id)
  computations.set(id,pending)
  if (kind === 'task') {
    pending.deadline = now() + computeTimeout
    background()
  }
  return child
}

function computeChild(a,r) {
  const id = a.pkg.id, active = computations.get(id)
  if (!active || a !== running.get(id) || active.epoch !== a.epoch ||
      active.owner !== running.get('relay')?.epoch) throw Error('compute grant')
  if (r.op === 'read') return computeRead(active.input,r.offset)
  if (id !== 'relay_task' || active.done || active.failed) throw Error('compute grant')
  if (r.op === 'output') return {size:computePiece,limit:computeLimit}
  if (r.op === 'result') {
    appendCompute(active,'output',r,computeLimit)
    active.done = r.done === true
  } else if (r.op === 'failed') active.failed = true
  else throw Error('compute operation')
  return {}
}

// Run with Node 24. Supply the relay directory and Slop Computer source tree.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { createRequire } from 'node:module'
import assert from 'node:assert/strict'

const [rr, slop, mode] = process.argv.slice(2)
const live = mode === 'live'
const RC = createRequire(import.meta.url)(slop + '/apps/relay/js/core.js')
const child = spawn(process.execPath, [rr+'/host/agent.mjs', ...(live ? [] : ['--fixture'])], {stdio: ['pipe','pipe','ignore']})
const incoming = createInterface({input:child.stdout})[Symbol.asyncIterator]()
let peak = 0
const ops = {}
async function request(payload) {
  const line = JSON.stringify(payload)
  ops[payload.op] = (ops[payload.op] || 0) + 1
  child.stdin.write(line+'\n')
  const reply = (await incoming.next()).value
  if (!reply) throw Error('Missing response')
  if (payload.op !== 'authorize') peak=Math.max(peak,Buffer.byteLength(line),Buffer.byteLength(reply))
  assert(peak <= 24576)
  return JSON.parse(reply)
}

globalThis.window = {relayCall(service, payload) {
  assert.equal(service,'agent')
  return request(payload)
}}
await import(rr+'/agent.js')
const agent=window.relayAgent
const tools=RC.TOOL_SPECS.map(spec=>({...spec,execute:()=>{throw Error('No active callback')}}))

function attach(session) {
  const parts=[],trace=[]
  const reducer = new RC.RunReducer(parts,{newPart(){},bump(){},log(){}})
  const start=Date.now()
  let first, answer
  session.on(e=>{
    if (!first) first=Date.now()-start
    if (answer==null && e.name==='ChatTextPatch') answer=Date.now()-start
    trace.push(e.name)
    reducer.apply(e)
  })
  return {parts,reducer,trace,stats(){return {
    model:reducer.model,elapsedMs:Date.now()-start,firstEventMs:first,firstTextMs:answer,
    events:trace.length,textPatches:trace.filter(n=>n==='ChatTextPatch').length,
    reasoningPatches:trace.filter(n=>n==='ChatReasoningPatch').length,
    tools:trace.filter(n=>n==='ChatFrontendToolCallRequested').length,
    ...reducer.usage,status:reducer.status,
  }}}
}
async function fake(models) {
  const key=RC.sessionKey('demo','balanced','',0)
  const opts={...RC.openOptions(models,'balanced','').opts,system:RC.SYSTEM,tools}
  let s=await agent.open(key,opts)
  assert(s.fresh)
  const input = '🦊🚀ïö'.repeat(5500)
  const first=attach(s)
  let answer=await s.send(input,{context:'a'.repeat(60000)})
  assert.equal(answer.text,'Fixture 1 · '+input)
  assert.equal(first.parts[0].md,answer.text)
  assert.equal(first.reducer.status,'done')
  s.close()
  s=await agent.open(key,opts)
  assert(!s.fresh)
  assert.equal((await s.send('two')).text,'Fixture 2 · two')
  assert((await agent.open(RC.sessionKey('demo','balanced','',1),opts)).fresh)
  await assert.rejects(()=>agent.open('bad',{model:'other/model'}),{code:'model_unavailable'})
  assert.equal((await request({op:'authorize'})).code,'not_allowed')
  assert.equal((await request({op:'fragment',data:btoa('{"op":"authorize"}'),final:true})).code,'not_allowed')
  const childTool=tools.find(t=>t.name==='spawn_subagents')
  childTool.execute=async ({ids},{signal})=>Promise.all(ids.map(async id=>{
    const child=await agent.open('child-'+id,{...opts,tools:tools.filter(t=>t!==childTool)})
    return (await child.send(id,{signal})).text
  }))
  const team=await agent.open('team',opts)
  const nested=attach(team)
  answer=await team.send('[tool:spawn_subagents] {"ids":["aa","bb"]}')
  assert(answer.text.includes('Fixture 1 · aa') && answer.text.includes('Fixture 1 · bb'))
  assert.equal(nested.reducer.usage.rounds,2)
  assert(nested.trace.includes('ChatFrontendToolResultReceived'))
  const nestedStats = nested.stats()
  childTool.execute=()=>input
  const large=await team.send('[tool:spawn_subagents] {}')
  assert(large.text.endsWith(input))
  const waits=[]
  for(const prompt of ['[wait]','[tool:spawn_subagents] {}']){
    const ctrl=new AbortController()
    childTool.execute=async (_,ctx)=>{
      const done=once(ctx.signal,'abort')
      ctrl.abort()
      await done
    }
    const q=await agent.open('stop'+prompt,opts)
    const r=attach(q)
    q.on(e=>{ if(prompt==='[wait]'&&e.name==='ChatRunStarted')ctrl.abort() })
    await assert.rejects(()=>q.send(prompt,{signal:ctrl.signal}),{code:'cancelled'})
    assert.equal(r.reducer.status,'stopped')
    waits.push(r.reducer.status)
    assert.equal((await q.send('again')).text,'Fixture 1 · again')
  }
  const stopped=await agent.open('pre-abort')
  await assert.rejects(()=>stopped.send('stop',{signal:AbortSignal.abort()}),{code:'cancelled'})
  const invalid=await agent.open('invalid')
  await assert.rejects(()=>invalid.send('[tool:unknown] {}'),{code:'invalid_request'})
  assert.equal((await invalid.send('again')).text,'Fixture 1 · again')
  const guard=await agent.open('max-round',{tools,maxRounds:1})
  await assert.rejects(()=>guard.send('[tool:spawn_subagents] {}'),{code:'max_rounds'})
  const caps=await agent.open('cap')
  await assert.rejects(()=>caps.send('text',{context:'x'.repeat(65537)}),{code:'prompt_too_large'})
  const hot=await agent.open('busy')
  const ctrl=new AbortController()
  const running=hot.send('[wait]',{signal:ctrl.signal})
  await assert.rejects(()=>hot.send('later'),{code:'run_active'})
  ctrl.abort()
  await assert.rejects(()=>running,{code:'cancelled'})
  console.log(JSON.stringify({kind:'fixture',unicodeBytes:Buffer.byteLength(input),nested:nestedStats,waits,peak,ops}))
}

async function real(models) {
  const tests = ['fast','balanced','deep']
  for (const choice of tests) {
    const options=RC.openOptions(models,choice,'').opts
    const simple={name:'lookup_code',description:'Look up a short public test code',inputSchema:{type:'object',properties:{},required:[]},execute:()=> 'GARDEN-482'}
    const s=await agent.open('live-'+choice,{...options,tools:[simple],maxRounds:3,system:'Follow the user instructions and use the provided tool exactly once.'})
    const run=attach(s)
    try {
      const out=await s.send('Call lookup_code once, then reply with only the returned code.',{signal:AbortSignal.timeout(120000)})
      console.log(JSON.stringify({kind:choice,...run.stats(),returnedExpected:out.text.includes('GARDEN-482')}))
    } catch(e) {
      console.log(JSON.stringify({kind:choice,...run.stats(),error:e.code??'failed'}))
    }
    s.close()
  }
}

try {
  if (live) {
    const {credentials}=await import(rr+'/host/import.mjs')
    const started=Date.now()
    const auth=await request({op:'authorize',credentials:await credentials()})
    assert(auth.ok)
    console.log(JSON.stringify({kind:'authorized',elapsedMs:Date.now()-started}))
  }
  const limits=await agent.limits()
  assert(limits.available)
  if(live) await real(limits.models)
  else await fake(limits.models)
} catch (e) {
  if (!live) console.error(e.stack?.slice(0,500))
  else console.error('Live test did not complete')
  process.exitCode=1
} finally {
  child.stdin.end()
  child.kill()
}

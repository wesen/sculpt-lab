// Host integration qualification. The browser, shipped document, services,
// SQLite harness, agent process and registered callbacks are real.
// The QEMU/Fleet Report connection is replaced here by an in-process call.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { execFileSync, spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { readFileSync, mkdtempSync, globSync } from 'node:fs'
import { resolve } from 'node:path'

const [rr,slop,mode] = process.argv.slice(2)
const live=mode==='live'
const {chromium}=createRequire(resolve(rr,'../../package.json'))('playwright-core')
const {buildSync}=createRequire(resolve(rr,'../../package.json'))('esbuild')
const [storage]=globSync(resolve(import.meta.dirname,'../../GENODE-043--*'))
const {records}=await import(resolve(storage,'scripts/02-records.mjs'))
const local=resolve(import.meta.dirname,'../sources/local')
const dir=mkdtempSync(resolve(local,'browser-'))
execFileSync(process.execPath,[rr+'/build.mjs',slop,dir],{stdio:'ignore'})
function factory(file) {
  const result=buildSync({entryPoints:[rr+'/'+file],bundle:true,format:'cjs',write:false})
  return new Function('module',result.outputFiles[0].text+'\nreturn module.exports.default')({})
}

const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome'})
const db=records(storage+'/sources/local/records',dir,'fleet -> relay -> call')
const agent=spawn(process.execPath,[rr+'/host/agent.mjs', ...(live? ['--allow','bling']:['--fixture'])],{stdio:['pipe','pipe','ignore']})
const lines=createInterface({input:agent.stdout})[Symbol.asyncIterator]()
let phase='start'
const counts={}
const peak={report:0,reply:0,agent:0}
let errors=0
try{
  await db.query(readFileSync(rr+'/schema.sql','utf8'),{},true)
  const vault=factory('vault/service.ts')({transport:async data=>{
    agent.stdin.write(JSON.stringify(data)+'\n')
    return JSON.parse((await lines.next()).value)
  }})
  phase='provision'
  const {credentials}=await import(rr+'/host/import.mjs')
  const provisioned=await vault.methods.provision(JSON.stringify(live?{bling:(await credentials()).bling}:{fixture:true}))
  assert(provisioned)
  const service=factory('service.ts')({
    query:db.query,
    async rpc(id,method,data){
      assert.equal(id,'vault')
      assert.equal(method,'run')
      peak.agent=Math.max(peak.agent,Buffer.byteLength(data))
      const {op}=JSON.parse(data)
      counts[op]=(counts[op]||0)+1
      return vault.methods.run(data)
    },
  })
  const page=await browser.newPage({viewport:{width:1380,height:900}})
  page.on('pageerror',()=>errors++)
  await page.exposeFunction('wire',async text=>{
    const {target,payload}=JSON.parse(text)
    peak.report=Math.max(peak.report,Buffer.byteLength(text))
    try {
      const reply=JSON.stringify({value:await service.relay(target,payload)})
      peak.reply=Math.max(peak.reply,Buffer.byteLength(reply))
      return reply
    }catch{ return JSON.stringify({error:'Operation failed'}) }
  })
  await page.evaluate(()=>{
    window.genode={log(){},async request(text){genode.onstate('state',await wire(text))}}
  })
  phase='boot'
  await page.setContent(readFileSync(dir+'/relay.html','utf8'))
  await page.waitForFunction(()=>window.__relay?.ready)
  assert(await page.evaluate(()=>AG.available))
  if(!live){
    phase='image'
    await page.evaluate(async()=>{
      const [cv,ctx]=canvas(2,2)
      ctx.fillRect(0,0,2,2)
      const src=await blobOf({src:cv.toDataURL('image/png')})
      const session=await relayAgent.open('image-test',{tools:[{
        name:'image', inputSchema:{type:'object'}, execute:()=>relayAgent.imageResult('sample',[src])
      }]})
      const answer=await session.send('[tool:image] {}',{images:[src]})
      if(!answer.text.endsWith('image returned sample'))throw Error('image check')
    })
  }
  phase='chat'
  const input={kind:'stats',title:'Two-round host calls',props:{items:[
    {label:'GLM',value:'2,077 ms'},{label:'DeepSeek',value:'5,845 ms'},{label:'Qwen4',value:'1,132 ms'}
  ]}}
  const prompt=live
    ? 'Use show_widget exactly once with kind stats and title “Two-round host calls”. Show these measured times in milliseconds: GLM 2077, DeepSeek 5845 and Qwen4 1132. Then reply with one sentence stating that these are single observations.'
    : '[tool:show_widget] '+JSON.stringify(input)
  await page.evaluate(prompt=>{
    const c=[...S.objs.values()].find(o=>o.type==='chat')
    c.model='deep'
    sendUser(c,prompt)
  },prompt)
  phase='finish'
  await page.waitForFunction(()=>[...S.objs.values()].some(c=>c.type==='chat'&&c.msgs.length>1&&!c.run),null,{timeout:120000})
  const observed=await page.evaluate(()=>{
    const c=[...S.objs.values()].find(o=>o.type==='chat')
    const m=c.msgs.at(-1)
    return {status:m.status,model:m.modelName,rounds:m.rounds,in:m.inTok,out:m.tokens,ms:Math.round(m.ms),
      widgets:[...S.objs.values()].filter(o=>o.type==='widget').map(o=>o.kind),
      parts:curParts(m).map(p=>p.t)}
  })
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
  await page.screenshot({path:local+'/'+mode+'-relay.png'})
  console.log(JSON.stringify({kind:mode+'-browser',observed,counts,peak,errors}))
  assert.equal(observed.status,'done')
  assert.equal(observed.widgets[0],'stats')
  assert.equal(observed.rounds,2)
  assert.equal(errors,0)
}catch(e){
  console.error('Browser qualification failed',phase,e.name)
  process.exitCode=1
}finally{
  await browser.close()
  agent.kill()
  db.close()
}

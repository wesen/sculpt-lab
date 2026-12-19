// Trusted examples only. There is no listener, networked model or host workspace.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdtempSync,globSync} from 'node:fs'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {createInterface} from 'node:readline'
import {base,read,fixture} from './manager.mjs'

const workspace = resolve(base,'workspace')
const relay = resolve(workspace,'studio/relay')
const slop = resolve(process.argv[3])
const out = resolve(process.argv[4])
const directory = mkdtempSync(resolve(out,'rom-'))
const example = readFileSync(new URL('observatory.html',import.meta.url),'utf8')
const probe = readFileSync(new URL('probe.js',import.meta.url),'utf8')
  .replace('__OBSERVATORY_SOURCE__',()=>JSON.stringify(example).replaceAll('<','\\u003c'))
writeFileSync(resolve(directory,'probe.js'),probe)
execFileSync(process.execPath,[resolve(relay,'build.mjs'),slop,directory,resolve(directory,'probe.js')],{stdio:'inherit'})
const [ticket] = globSync(resolve(import.meta.dirname,'../../GENODE-043--*'))
const {records} = await import(resolve(ticket,'scripts/02-records.mjs'))
const require = createRequire(resolve(workspace,'package.json'))
const {chromium} = require('playwright-core')
const {buildSync} = require('esbuild')
const compiled = buildSync({entryPoints:[resolve(relay,'service.ts')],bundle:true,format:'cjs',write:false})
const code = compiled.outputFiles[0].text
const factory = new Function('module',code+'\nreturn module.exports.default')({})
const db = records(resolve(ticket,'sources/local/records'),directory,'fleet -> relay -> call')
await db.query(read('workspace/studio/relay/schema.sql'),{},true)
const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome'})
const provider = spawn(process.execPath,[resolve(relay,'host/agent.mjs'),'--fixture'],{stdio:['pipe','pipe','inherit']})
const lines = createInterface({input:provider.stdout})[Symbol.asyncIterator]()
const f = fixture()
const errors = [], markers = [], liveChats = new Set()
let maxLive = 0
let requests = 0, maxBytes = 0
try {
  const page = await browser.newPage({viewport:{width:850,height:570}})
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{if (m.type()==='error') console.error(m.text())})
  const service = factory({
    query: db.query,
    compute: async r => {
      requests++
      maxBytes = Math.max(maxBytes,Buffer.byteLength(JSON.stringify({op:'relay',target:'compute',payload:r})))
      // The manager harness owns a deterministic clock. Only the real guest
      // has the native Timer service and must wait for the full deadline.
      if (r.op === 'poll' && markers.at(-1) === 'G046 watchdog start') f.advance(10000000)
      const value = await f.send(r)
      if (r.op === 'start' && r.kind === 'task') f.runTask()
      return value
    },
    rpc:async (id,method,data) => {
      assert.equal(id,'vault')
      assert.equal(method,'run')
      provider.stdin.write(data+'\n')
      const reply = (await lines.next()).value
      const {op,id:key} = JSON.parse(data)
      if (op === 'send') liveChats.add(key)
      if (op === 'poll' && JSON.parse(reply).done) liveChats.delete(key)
      maxLive = Math.max(maxLive,liveChats.size)
      return reply
    }
  })
  await page.exposeFunction('wire',async text=>{
    const {op,target,payload} = JSON.parse(text)
    assert.equal(op,'relay')
    try { return JSON.stringify({value:await service.relay(target,payload)}) }
    catch (e) { return JSON.stringify({error:e.message}) }
  })
  await page.exposeFunction('mark',text=>{markers.push(text);console.log(text)})
  await page.evaluate(()=>{
    window.__manual46 = true
    window.genode = { log:mark,async request(text){ genode.onstate('state',await wire(text)) } }
  })
  await page.setContent(readFileSync(resolve(directory,'relay.html'),'utf8'))
  await page.waitForFunction(()=>window.__relay?.ready)
  assert.deepEqual(errors,[])
  const versions = await page.evaluate(async code => {
    const c = mkChat('Energy')
    window.run = new Run(c,{id:'m1',branches:[[]],bi:0})
    window.ctx = {signal:run.ctl.signal,callId:'fixture'}
    const ask = async (name,input) => {
      await startRun(c,{prompt:'[tool:'+name+'] '+JSON.stringify(input)})
      if (c.msgs.at(-1).status !== 'done') throw Error('fixture failed '+name)
    }
    const find = () => [...S.objs.values()].find(o=>o.type === 'artifact' && o.title === 'Observatory')
    c.mode = 'read'
    await ask('create_artifact',{title:'Observatory',code})
    if (find() || !c.events.some(e=>e.type === 'tool_blocked')) throw Error('read-only edit')
    c.mode = 'auto'
    await ask('create_artifact',{title:'Observatory',code})
    const {id} = find()
    const next = code.replace('06:00','09:00')
    await ask('update_artifact',{id,code:next})
    closeSession(chatKey(c))
    const first = await TOOLS.read_artifact(run,{id,version:1})
    const second = await TOOLS.read_artifact(run,{id})
    openTab('artifact',id)
    window.artifactId = id
    return [first.output.includes('06:00'),second.output.includes('09:00'),S.objs.get(id).versions.length]
  },example)
  assert.deepEqual(versions,[true,true,2])
  assert.equal(await page.locator('iframe').count(),0)
  await page.getByText('Diff',{exact:true}).click()
  assert.match(await page.locator('.artsc').innerText(),/1 lines added/)
  await page.getByText('Preview',{exact:true}).click()
  const previews = []
  for (const [version,initial] of [['v1','06:00'],['v2','09:00']]) {
    await page.getByText(version,{exact:true}).click()
    await page.getByText('Open in Atlas').click()
    await page.getByText(/Preview requested/).waitFor()
    const child = f.fleet.running.get('relay_preview')
    const preview = await browser.newPage({viewport:{width:800,height:768}})
    await preview.exposeFunction('getPreview',async message=>{
      const {op,target,payload} = JSON.parse(message)
      assert.equal(op,'relay')
      assert.equal(target,'compute')
      return f.fleet.handle({op:'compute',epoch:child.epoch,data:payload},3)
    })
    await preview.evaluate(()=>{
      window.genode = {async request(s){ genode.onstate('state',JSON.stringify(await getPreview(s))) }}
    })
    await preview.setContent(readFileSync(resolve(directory,'relay_preview.html'),'utf8'))
    const next = preview.getByText('Next hour',{exact:false})
    await next.waitFor()
    assert.equal(await preview.evaluate(()=>typeof genode),'undefined')
    assert.equal(await preview.locator('#hour').innerText(),initial)
    await next.click()
    previews.push([child.epoch,initial,await preview.locator('#hour').innerText()])
    if (process.argv[4]) await preview.screenshot({path:resolve(process.argv[4],version+'.png')})
    await preview.close()
  }
  assert.deepEqual(previews.map(row=>row[2]),['07:00','10:00'])
  assert.ok(previews[1][0]>previews[0][0])
  await page.getByText('Stop preview').click()
  await page.getByText('Preview stopped.').waitFor()
  assert.ok(!f.fleet.running.has('relay_preview'))

  const tasks = await page.evaluate(async ()=>{
    const {output} = await TOOLS.run_js(run,{code:'console.log(env.artifacts.list()[0].title); return [typeof host,typeof genode,typeof fetch,env.artifacts.get("Observatory").versions].join("/")'},ctx)
    const [large,syntax] = await Promise.all([
      runInWorker('return env.docs.get("d").markdown',{docs:[{id:'d',markdown:'🧭'.repeat(20000)}]}),
      runInWorker('return (',{ })
    ])
    const controller = new AbortController()
    const stalled = runInWorker('return new Promise(()=>{})',{},controller.signal)
    setTimeout(()=>controller.abort(),100)
    const cancelled = await stalled
    const retry = await runInWorker('return 6*7',{})
    return {output,large:large.value === '🧭'.repeat(20000),syntax:syntax.error,cancelled:cancelled.error,retry:retry.value}
  })
  assert.equal(tasks.output,'Observatory\nundefined/undefined/undefined/2')
  assert.ok(tasks.large)
  assert.match(tasks.syntax,/SyntaxError/)
  assert.equal(tasks.cancelled,'stopped')
  assert.equal(tasks.retry,42)
  assert.ok(!f.fleet.running.has('relay_task'))
  assert.ok(maxBytes < 32768)
  const images = await page.evaluate(async ()=>{
    const card = {}
    await TOOLS.render_svg(run,{svg:'<svg viewBox="0 0 2 1"><rect width="2" height="1" fill="teal"/></svg>',width:96},ctx,card)
    const id = card.images[0]
    const stats = await TOOLS.analyze_image(run,{id},ctx,{})
    await TOOLS.edit_image(run,{id,op:'invert'},ctx,card)
    const image = S.objs.get(card.images[0])
    await saveFile('energy.png',dataUrlBytes(image.src))
    await saveFile('energy.md','# Energy')
    await saveFile('energy.pdf',await mdToPdf('Energy','# Sun'))
    await saveFile('energy.html',await exportBundle({view:'artifact',ref:artifactId}))
    const block = new Uint8Array(2 * 3 * 4096 + 1).map((_,i)=>i)
    await saveFile('boundary.png',block)
    const restored = dataUrlBytes(await relayStore.files.read('exports/boundary.png'))
    if (restored.length !== block.length || !restored.every((v,i)=>v === block[i])) throw Error('base64 boundary')
    const pdf = await relayStore.files.read('exports/energy.pdf')
    const html = await relayStore.files.read('exports/energy.html')
    return {image:[image.w,image.h],stats:stats.output.includes(id),png:await relayStore.files.read('exports/energy.png') === image.src,
      pdf:atob(pdf.split(',')[1]).slice(0,5),text:await relayStore.files.read('exports/energy.md'),
      html:html.includes('Observatory') && html.includes('data-relay-export="1"'),htmlUnits:html.length}
  })
  assert.deepEqual(images.image,[96,48])
  assert.ok(images.stats && images.png && images.html)
  assert.equal(images.text,'# Energy')
  assert.equal(images.pdf,'%PDF-')
  await assert.rejects(page.evaluate(()=>relayDownloads.save({filename:'../x',data:'no'})),/single file name/)
  const subagents = await page.evaluate(async ()=>{
    if (AG.budget.proto !== 'Report' || AG.budget.kids !== 2) throw Error('child session policy')
    const {output} = await TOOLS.spawn_subagents(run,{tasks:[{title:'A',prompt:'East'},{title:'B',prompt:'West'}]},ctx)
    return {output,active:AG.sessions.size}
  })
  assert.match(subagents.output,/Fixture 1 · East/)
  assert.match(subagents.output,/Fixture 1 · West/)
  assert.equal(subagents.active,0)
  assert.equal(maxLive,2)
  assert.deepEqual(errors,[])
  await page.evaluate(()=>test46())
  await page.waitForFunction(()=>!!document.querySelector('.artsc'))
  for (const name of ['task','syntax','watchdog','artifact','preview','markdown','pdf','png'])
    assert.ok(markers.some(s=>s.startsWith('G046 '+name+' ok ')),name)
  await page.evaluate(()=>relayCompute.stop())
  assert.doesNotMatch(f.logs.join('\n'),/Observatory|East|West/)
  console.log(JSON.stringify({browser:browser.version(),versions,previews,tasks,requests,maxBytes,images,subagents,maxLive},null,2))
} finally {
  db.close()
  provider.stdin.end()
  await browser.close()
}

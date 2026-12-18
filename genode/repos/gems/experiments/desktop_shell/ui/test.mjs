import assert from 'node:assert/strict'
import {chromium} from 'playwright-core'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'

const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try {
  const p=await browser.newPage({viewport:{width:1920,height:1080}})
  p.on('pageerror',console.error)
  await p.addInitScript(()=>{
    window.genode={log:console.log,publish:s=>window.scene=s,request:s=>window.command=s}
  })
  await p.goto(pathToFileURL(resolve('dist/index.html')).href)
  const windows=[{app:'web',id:4,w:1024,h:992},{app:'folio',id:6,w:800,h:992},{app:'pad',id:9,w:560,h:360}]
  const update=(serial,windows)=>p.evaluate(([serial,windows])=>{
    genode.onstate('windows',JSON.stringify({serial,windows}))
  },[serial,windows])
  const scene=()=>p.evaluate(()=>window.scene)
  await update(1,windows)
  assert.match(await scene(),/id: 4 . x: 30 . y: 81 . w: 1024 . h: 992/)
  await p.getByRole('button',{name:'Applications'}).click()
  await p.keyboard.type('ske')
  await p.keyboard.press('Enter')
  assert.match(await scene(),/focus: 9/)
  await p.mouse.move(720,266);await p.mouse.down();await p.mouse.move(1100,400);await p.mouse.up()
  const slot=await p.locator('section[data-layer="9"]').boundingBox()
  assert.equal(slot.x,1010)
  await p.getByLabel('Minimize Sketch').click()
  assert.doesNotMatch(await scene(),/id: 9 /)
  await p.getByRole('button',{name:'Sketch',exact:true}).click()
  assert.match(await scene(),/focus: 9/)
  await p.getByLabel('Resize Sketch').hover()
  await p.mouse.down();await p.mouse.move(1650,800);await p.mouse.up()
  assert.match(await p.evaluate(()=>window.command),/id: 9 . width: 640 . height: 382/)
  await update(2,windows.slice(0,2))
  assert.doesNotMatch(await scene(),/id: 9 /)
  await update(3,[...windows.slice(0,2),{...windows[2],id:1033}])
  await p.getByRole('button',{name:'Sketch',exact:true}).click()
  assert.match(await scene(),/focus: 1033/)
  const toggle=p.getByRole('button',{name:'Components',exact:true})
  console.log('Components button',await toggle.boundingBox())
  await toggle.click()
  assert.match(await p.evaluate(()=>window.command),/inspect .*open: yes/)
  assert.match(await scene(),/focus: 0/)
  const children=[
    {name:'browser',deps:['wm','wm','system_clock'],bytes:734003200,caps:190},
    {name:'wm',deps:[],caps:120},
    ...Array.from({length:14},(_,i)=>({name:'js_'+i,deps:['wm']}))]
  const report=rows=>p.evaluate(r=>genode.onstate('components',JSON.stringify(r)),rows)
  await report(children)
  assert.equal(await p.locator('h1').innerText(),'Window manager')
  await p.locator('.clients .peer button').filter({hasText:'Web'}).click()
  assert.equal(await p.locator('.providers .peer').count(),2)
  assert.equal(await p.locator('.metric b').first().innerText(),'700.0 MiB')
  await p.locator('.providers button').filter({hasText:'Window manager'}).click()
  assert.equal(await p.locator('h1').innerText(),'Window manager')
  await p.getByLabel('Next clients').click()
  assert.equal(await p.locator('.clients .peer').count(),7)
  await p.keyboard.type('web')
  await p.keyboard.press('Enter')
  assert.equal(await p.locator('h1').innerText(),'Web')
  await report([{...children[0],bytes:1048576}])
  assert.equal(await p.locator('.metric b').first().innerText(),'1.0 MiB')
  await p.keyboard.press('Escape')
  assert.match(await p.evaluate(()=>window.command),/inspect .*open: no/)
  assert.match(await scene(),/focus: 1033/)
  await report(children)
  assert.equal(await p.locator('.inspector').count(),0)
  console.log('PASS inspector navigation, deduplication, paging, filtering, live counters and focus restoration')
  console.log('PASS measured geometry, search, drag, minimize, restore, resize, removal, new identity')
} finally { await browser.close() }

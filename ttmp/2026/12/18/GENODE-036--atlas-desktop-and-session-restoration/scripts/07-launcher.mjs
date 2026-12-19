// From the Genode source root. Load the existing Fleet bundle unchanged. The fixture
// substitutes genode.request/publish and supplies explicit catalog and registry events.
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {execFileSync} from 'node:child_process'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'

const ui=resolve('repos/gems/experiments/desktop_shell/ui')
const html=ui+'/dist/index.html'
const {chromium}=createRequire(ui+'/package.json')('playwright-core')
console.log('Fleet bundle SHA256',execFileSync('sha256sum',[html],{encoding:'utf8'}).split(' ')[0])
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try{
  const page=await browser.newPage({viewport:{width:1920,height:1080}})
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.addInitScript(()=>{
    window.queue=[]
    window.genode={log(){},request:s=>queue.push(JSON.parse(s)),publish:s=>window.scene=s}
  })
  const load=()=>page.goto(pathToFileURL(html).href)
  const state=(topic,data)=>page.evaluate(([t,d])=>genode.onstate(t,JSON.stringify(d)),[topic,data])
  const scene=()=>page.evaluate(()=>window.scene)
  const drain=()=>page.evaluate(()=>queue.splice(0))
  const click=name=>page.getByRole('button',{name,exact:true}).click()
  const press=key=>page.keyboard.press(key)
  const type=text=>page.keyboard.type(text)
  const color=()=>page.evaluate(()=>getComputedStyle(document.querySelector('nav')).backgroundColor)
  const entries=()=>page.locator('.entry b').allTextContents()
  const dock=()=>page.locator('nav .tasks button').allTextContents()
  const task={app:'fleet/tasks',id:17,w:800,h:768}
  const note={app:'fleet/notebook',id:18,w:800,h:768}
  let serial=0
  const registry=(...windows)=>state('windows',{serial:++serial,windows})
  const item={version:1,network:false,window:true,epoch:0,state:'stopped',database:'private',
    resources:{ram:64,caps:1024},imports:[]}
  const tasks={...item,id:'tasks',title:'Agenda',epoch:1,state:'ready'}
  const book={...item,id:'notebook',title:'Notebook'}
  const pulse={...item,id:'pulse',title:'Pulse',epoch:2,state:'ready',window:false,database:'none'}
  const web={...pulse,id:'web',title:'Web',epoch:0,state:'staged',network:true,imports:['pulse.next']}
  const catalog={apps:[tasks,book,pulse],pending:[web],events:['Pulse · ready epoch=2'],
    settings:{theme:'sage',layout:[],apps:[],restore:false}}
  const reply=()=>state('fleet',catalog)
  async function list(){
    assert.deepEqual(await drain(),[{op:'desktop',action:'list'}])
    await reply()
  }
  async function menu(name='Applications'){
    await click(name)
    await list()
  }
  async function drag(dx,dy){
    const {x,y}=await page.locator('article header').filter({hasText:'Tasks'}).boundingBox()
    await page.mouse.move(x+80,y+16)
    await page.mouse.down()
    await page.mouse.move(x+80+dx,y+16+dy)
    await page.mouse.up()
    return {x:x+dx,y:y+dy}
  }
  await load()
  await registry(task)
  await list()
  const sage=await color()
  await menu()
  assert.deepEqual(await entries(),['Agenda','Notebook','Pulse'])
  assert.deepEqual(await dock(),['Tasks'])
  await type('PULse')
  assert.deepEqual(await entries(),['Pulse'])
  await press('Enter')
  assert.deepEqual(await drain(),[])
  await click('Details pulse')
  assert.match(await page.locator('.entry p').innerText(),/Service · Offline · No database/)
  assert.deepEqual(await dock(),['Tasks'])
  await press('Escape')
  await click('Minimize Tasks')
  assert.doesNotMatch(await scene(),/id: 17 /)
  await menu()
  await type('agenda')
  assert.deepEqual(await entries(),['Agenda'])
  await press('Enter')
  assert.match(await scene(),/focus: 17\n/)
  assert.deepEqual(await drain(),[])
  await menu()
  await type('tasksz')
  assert.deepEqual(await entries(),[])
  await press('Backspace')
  assert.deepEqual(await entries(),['Agenda'])
  await press('Escape')
  await menu()
  await type('note')
  await press('Enter')
  assert.deepEqual(await drain(),[{op:'desktop',action:'start',id:'notebook'}])
  Object.assign(book,{state:'ready',epoch:3})
  await reply()
  assert.deepEqual(await dock(),['Tasks'])
  await registry(task,note)
  assert.deepEqual(await dock(),['Tasks','Notebook'])
  console.log('PASS title and ID search, Backspace, active minimize/activate, headless details, stopped start before registration')

  await menu('Review · 1')
  assert.match(await page.locator('.entry p').innerText(),/Service · Network · No database · pulse.next/)
  await click('Install')
  assert.deepEqual(await drain(),[{op:'desktop',action:'apply',...web}])
  catalog.pending=[]
  catalog.apps.push({...web,state:'stopped'})
  catalog.events.unshift('Web · installed')
  await reply()
  assert.match(await page.locator('.catalog').innerText(),/No packages awaiting review/)
  await menu('Activity')
  assert.deepEqual(await page.locator('.event').allTextContents(),catalog.events)
  await press('Escape')
  console.log('PASS review grants and install command, acknowledged empty review and ordered activity')

  await click('Minimize Notebook')
  const moved=await drag(85,41)
  await menu()
  await menu('Settings')
  await click('slate')
  await click('Launch saved apps at boot')
  await click('Save workspace')
  const [save,...extra]=await drain()
  assert.deepEqual(extra,[])
  assert.equal(save.layout.length,2)
  assert.deepEqual(save.layout.find(p=>p.id==='tasks'),{id:'tasks',...moved,hidden:false})
  assert.equal(save.layout.find(p=>p.id==='notebook').hidden,true)
  assert.deepEqual(save,{op:'desktop',action:'save',layout:save.layout,theme:'slate',restore:true})
  catalog.settings={theme:save.theme,restore:save.restore,layout:save.layout,apps:['tasks','notebook','pulse']}
  await reply()
  assert.equal(await color(),'rgb(48, 63, 82)')
  assert.notEqual(await color(),sage)
  await press('Escape')
  const unsaved=await drag(23,19)
  await menu()
  await press('Escape')
  assert.match(await scene(),new RegExp('id: 17 .*x: '+unsaved.x+' .*y: '+(unsaved.y+34)+' '))
  console.log('PASS appearance, explicit save and unsaved movement survives catalog refresh',JSON.stringify(save))

  for(const order of ['registry first','catalog first']){
    await load()
    if(order==='catalog first')await reply()
    await registry({...note,id:31},{...task,id:32})
    await list()
    const restored=await scene()
    assert.match(restored,/focus: 32\n/)
    assert.doesNotMatch(restored,/id: (17|18|31) /)
    const client='+ layer | id: 32 | x: '+moved.x+' | y: '+(moved.y+34)+' | w: 800 | h: 768'
    assert.ok(restored.includes(client),restored)
    assert.equal(await color(),'rgb(48, 63, 82)')
    await click('Notebook')
    assert.match(await scene(),/focus: 31\n/)
    console.log('PASS',order,'restores replacement handle and hidden peer;',client)
  }
  assert.deepEqual(errors,[])
}finally{
  await browser.close()
}

import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
const {chromium}=createRequire(resolve('repos/gems/experiments/workspace/package.json'))('playwright-core')
const dir=resolve(dirname(fileURLToPath(import.meta.url)),'../sources/local')
const url='http://127.0.0.1:8081'
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
const page=await browser.newPage({viewport:{width:1060,height:870}})
page.on('pageerror',e=>console.error(e.message))
const api=async body=>{
  const r=await page.request.post(url+'/api',{headers:{Origin:url},data:body})
  return r.json()
}
const stats=()=>api({op:'stats'})
const shot=name=>page.screenshot({path:dir+'/'+name+'.png'})
const sdk='repos/gems/experiments/workspace/studio'
const read=()=>api({op:'read'})
const app=page.getByLabel('Application')
const view=async(id)=>{
  await app.selectOption(id)
  await page.waitForFunction(id=>document.querySelector('footer').innerText.includes(id+' ·'),id)
}
const click=async name=>page.getByRole('button',{name,exact:true}).click()
try{
  await page.goto(url,{waitUntil:'domcontentloaded'})
  await page.getByText('My tasks').waitFor()
  const original=await read()
  assert(!('service' in original)&&!('schema' in original))
  if(process.argv[3]==='install'){
    assert.deepEqual(original.choices.map(c=>c.id),['tasks'])
    await page.getByLabel('Task title').fill('Keep the board separate')
    await click('Add task')
    await page.getByText('Keep the board separate').waitFor()
    assert((await api({op:'install',package:{}})).error)
    const t=performance.now()
    execFileSync('python3',['-B',sdk+'/deploy.py','../'+process.argv[2]+'.operator',sdk+'/apps/tally'],{stdio:'inherit'})
    await page.waitForFunction(()=>document.querySelectorAll('select option').length===2)
    console.log('Install visible after ms',Math.round(performance.now()-t))
    assert.equal((await read()).id,'tasks')
    await view('tally')
    await page.getByText('Field observations').waitFor()
    for(let i=1;i<=3;i++){
      await click('Add observation')
      await page.getByText(i+(i===1?' entry':' entries')+' this session').waitFor()
    }
    const prev=await read()
    assert.deepEqual(prev.state,{total:3,clicks:3})
    await shot('tally')
    await click('Restart')
    await page.getByText('0 entries this session').waitFor()
    const now=await read()
    assert.equal(now.instance,prev.instance+1)
    assert.deepEqual(now.state,{total:3,clicks:0})
    assert.equal((await api({op:'act',instance:prev.instance,method:'count'})).error,'stale instance')
    console.log('Restart retained total=3, reset clicks=0, rejected stale action')
    await view('tasks')
  }
  const board=await read()
  assert.equal(board.state.length,1)
  assert.equal(board.state[0].title,'Keep the board separate')
  assert.deepEqual(board.choices.map(c=>c.id),['tally','tasks'])
  await view('tally')
  const final=await read()
  assert.deepEqual(final.state,{total:3,clicks:0})
  console.log('Catalog and data verified',final.id,final.version,final.instance,final.state,await stats())
  await shot('restarted')
}finally{await browser.close()}

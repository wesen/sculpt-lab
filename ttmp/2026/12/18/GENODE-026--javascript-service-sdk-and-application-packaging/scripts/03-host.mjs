import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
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
try {
  await page.goto(url)
  await page.getByText('My tasks').waitFor()
  const titles=['Confirm the Atlas session','Review the designer’s draft','Send Sam\'s agenda']
  if(process.argv[2]==='seed'){
    for(const title of titles){
      await page.getByLabel('Task title').fill(title)
      await page.getByRole('button',{name:'Add task'}).click()
      await page.getByText(title).waitFor()
    }
    assert.equal((await api({op:'sdk',sql:'SELECT 1'})).error,'invalid request')
    assert.equal((await api({op:'act',instance:1,method:'constructor'})).error,'unknown action')
    console.log('Created 3, blocked SQL and inherited method')
    await shot('board')
    const first=await stats()
    await page.waitForTimeout(3000)
    console.log('Idle snapshot reads in 3s',(await stats()).reads-first.reads)
  }else {
    const s=await api({op:'read'})
    assert.equal(s.state.length,3)
    assert(s.state.some(t=>t.title===titles[2]&&t.done===1))
    console.log('Guest toggle visible at host. Three tasks, one complete.')
    await shot('saved')
  }
  console.log(await stats())
} finally {await browser.close()}

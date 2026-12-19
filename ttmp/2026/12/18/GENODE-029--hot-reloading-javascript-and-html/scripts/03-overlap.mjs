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
// Use a disposable overlay, with Tally selected. Hold a real invalidation read
// until the user has clicked. This forces overlap without using a sleep.
try{
  await page.goto(url,{waitUntil:'domcontentloaded'})
  await page.locator('.count strong').waitFor()
  const initial=await api({op:'read'})
  const step=initial.version===1?1:5
  await page.evaluate(()=>{
    const original=window.fetch
    window.fetch=async(...args)=>{
      const op=JSON.parse(args[1].body).op
      if(op==='read'&&!window.release){
        await new Promise(done=>{window.release=done})
      }
      return original(...args)
    }
  })
  const first=await api({op:'act',method:'count',instance:initial.instance})
  await page.waitForFunction(()=>!!window.release)
  await page.getByRole('button',{name:/Add (five )?observations?/}).click()
  await page.evaluate(()=>window.release())
  await page.waitForFunction(n=>Number(document.querySelector('.count strong').innerText)>=n,first.state.total)
  await page.waitForFunction(()=>!document.querySelector('.tally button').disabled)
  const end=await api({op:'read'})
  console.log('Initial total',initial.state.total,'after independent write',first.state.total,'after concurrent click',end.state.total)
  assert.equal(end.state.total,initial.state.total+2*step)
}finally{await browser.close()}

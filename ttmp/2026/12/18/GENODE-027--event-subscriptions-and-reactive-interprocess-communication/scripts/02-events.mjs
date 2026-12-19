import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
import {readdirSync} from 'node:fs'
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
const day=resolve(dir,'../../..')
const driver=resolve(day,readdirSync(day).find(f=>f.startsWith('GENODE-026--')),'scripts/04-atlas.py')
async function ready(p){
  p.on('pageerror',e=>console.error(e.message))
  await p.goto(url,{waitUntil:'domcontentloaded'})
  await p.getByText('My tasks').waitFor()
}
async function idle(){
  const before=await stats()
  await page.waitForTimeout(3000)
  const after=await stats()
  console.log('idle reads in 3s',after.reads-before.reads,after)
  assert.equal(after.reads,before.reads)
}
try{
  await ready(page)
  const second=await browser.newPage()
  await ready(second)
  await idle()
  const state=await api({op:'read'})
  const act=title=>api({op:'act',method:'add',args:{title},instance:state.instance})
  const base=state.generation
  assert.equal((await act('')).error,'invalid request')
  assert.equal((await stats()).generation,base)
  const label='Publish the release '+(base+1)
  const t=performance.now()
  await act(label)
  await Promise.all([page,second].map(p=>p.getByText(label).waitFor()))
  console.log('Both tabs received first change in ms',Math.round(performance.now()-t))
  execFileSync('python3',['-B',driver,process.argv[2],'toggle'])
  for(const p of [page,second])await p.getByRole('button',{name:label,pressed:true}).waitFor()
  console.log('Both tabs observed native toggle')
  await second.close()
  await Promise.all(['Write the changelog','Review the package','Run the tests'].map(act))
  const next=await browser.newPage()
  await ready(next)
  for(const p of [page,next]){
    await p.getByText('Run the tests').waitFor()
    await p.waitForFunction(n=>document.querySelector('footer').innerText.includes('change '+n),base+5)
  }
  console.log('Reconnect and burst converged on generation',base+5)
  await shot('events')
  await idle()
}finally{await browser.close()}

// From Genode source, run with a fresh guest and an empty database.
import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
const {chromium}=createRequire(resolve('repos/gems/experiments/workspace/package.json'))('playwright-core')
const dir=resolve(dirname(fileURLToPath(import.meta.url)),'../sources/local')
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
const p=await browser.newPage({viewport:{width:1100,height:888}})
p.on('pageerror',console.error)
const api=async body=>{
  const response=await p.request.post('http://127.0.0.1:8080/api',{
    data:body,headers:{Origin:'http://127.0.0.1:8080'}
  })
  return response.json()
}
const inspect=()=>api({op:'inspect'})
async function measure(name){
  const a=await inspect()
  await p.waitForTimeout(3000)
  const b=await inspect()
  const count=r=>r.totals.ok+r.totals.error+r.totals.conflict
  console.log(name,'3s commands',count(b)-count(a),'snapshots',b.inspections-a.inspections)
}
try{
  await p.goto('http://127.0.0.1:8080/')
  await p.getByText('Saved',{exact:true}).waitFor()
  const atlas=process.argv[2]==='inspecting'?'Atlas inspection':'Atlas editor'
  await measure('Host editor and '+atlas)
  await p.getByRole('button',{name:'Activity'}).click()
  await p.getByText('Service activity').waitFor()
  await measure('Host inspection and '+atlas)
  const note=await api({op:'create',title:'Field notes',folder:'Lab',body:'First'})
  assert.equal(note.revision,1)
  await api({op:'get',id:note.id})
  await api({...note,op:'save',body:'Second'})
  const stale=await api({...note,op:'save',body:'Stale'})
  assert.equal(stale.error,'conflict')
  await api({op:'search',q:'Second'})
  await p.locator('td .conflict').first().waitFor()
  await p.screenshot({path:dir+'/activity.png'})
  const snapshot=await inspect()
  console.log(JSON.stringify(snapshot))
  console.log('Host inspector updated during live writes.')
}finally{await browser.close()}

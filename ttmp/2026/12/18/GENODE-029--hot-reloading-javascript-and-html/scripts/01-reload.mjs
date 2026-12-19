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
import {execFileSync} from 'node:child_process'
import {cpSync,mkdtempSync,readFileSync,writeFileSync} from 'node:fs'
const sdk='repos/gems/experiments/workspace/studio'
const read=()=>api({op:'read'})
const current=()=>page.locator('.count strong').innerText()
const color=()=>page.locator('.count').evaluate(el=>getComputedStyle(el).color)
const verify=async total=>{
  await page.getByText('Survey observations').waitFor()
  assert.equal(await page.locator('.crumb').textContent().then(x=>x.trim()),'Tally / Live survey')
  assert.equal(await color(),'rgb(97, 71, 128)')
  assert.equal(await current(),String(total))
}
try{
  await page.goto(url,{waitUntil:'domcontentloaded'})
  if(process.argv[3]==='recover'){
    await page.getByText('My tasks').waitFor()
    await page.getByLabel('Application').selectOption('tally')
    await verify(8)
    const final=await read()
    assert.equal(final.version,2)
    assert.deepEqual(final.state,{total:8,clicks:0})
    console.log('Cold boot',final.id,final.version,final.state)
    await shot('cold')
  }else{
    await page.getByText('Field observations').waitFor()
    const original=await read()
    assert.equal(original.version,1)
    assert.deepEqual(original.state,{total:3,clicks:0})
    assert.equal(await color(),'rgb(44, 94, 84)')
    console.log('Base',original.id,original.version,original.instance,original.generation,original.state,await color())
    await shot('before')
    const marker=await page.evaluate(()=>document.studioMarker=Math.random())
    let navigations=0
    page.on('framenavigated',()=>navigations++)
    const tmp=mkdtempSync(dir+'/tally-')
    cpSync(sdk+'/apps/tally',tmp,{recursive:true})
    function edit(name,before,after){
      const path=tmp+'/'+name,source=readFileSync(path,'utf8')
      assert(source.includes(before))
      writeFileSync(path,source.replace(before,after))
    }
    const deploy=()=>execFileSync('python3',['-B',sdk+'/deploy.py','--reload','../'+process.argv[2]+'.operator',tmp],{encoding:'utf8',stdio:'pipe'})
    const reject=async(name,pattern)=>{
      assert.throws(deploy,err=>{
        console.log(name,err.stderr.split('\n').filter(s=>pattern.test(s))[0]?.trim())
        return pattern.test(err.stderr)
      })
      assert.deepEqual(await read(),original)
      assert.equal(await current(),'3')
    }
    edit('manifest.json','"version":1','"version":2')
    edit('header.html','Field journal','Live survey')
    edit('style.css','#2c5e54','#614780')
    edit('view.tsx','Field observations','Survey observations')
    edit('view.tsx','Add observation','Add five observations')
    edit('service.ts','value=value+1','value=value+5')
    edit('service.ts','let clicks=0','let clicks=)')
    await reject('Compiler rejection',/ERROR/)
    edit('service.ts','let clicks=)','let clicks=0')
    edit('schema.sql','counter(','counter_v2(')
    await reject('Schema rejection',/Studio rejected/)
    edit('schema.sql','counter_v2(','counter(')
    edit('service.ts','SELECT value FROM','SELECT absent FROM')
    await reject('Snapshot rejection',/Studio rejected/)
    edit('service.ts','SELECT absent FROM','SELECT value FROM')
    const t=performance.now()
    console.log(deploy().trim())
    await verify(3)
    console.log('Verified replacement after ms',Math.round(performance.now()-t))
    const next=await read()
    assert.equal(next.instance,original.instance+1)
    assert.equal(next.generation,original.generation+1)
    assert.equal(next.version,2)
    assert.equal((await api({op:'act',method:'count',instance:original.instance})).error,'stale instance')
    await page.getByRole('button',{name:'Add five observations'}).click()
    await page.getByText('1 entry this session').waitFor()
    await verify(8)
    const end=await read()
    assert.deepEqual(end.state,{total:8,clicks:1})
    assert.equal(await page.evaluate(()=>document.studioMarker),marker)
    assert.equal(navigations,0)
    console.log('Same document, zero navigations, stale instance rejected')
    console.log('Final',end.id,end.version,end.instance,end.generation,end.state,await color())
    await shot('after')
  }
}finally{await browser.close()}

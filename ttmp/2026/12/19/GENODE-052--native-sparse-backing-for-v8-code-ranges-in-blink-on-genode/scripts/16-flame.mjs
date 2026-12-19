// Run with node from the lab checkout after building and starting Observatory.
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {join,resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {mkdirSync,readdirSync} from 'node:fs'
const here=dirname(fileURLToPath(import.meta.url))
const day=resolve(here,'../../../18')
const ui=join(day,readdirSync(day).find(n=>n.startsWith('GENODE-013--')),'scripts/console')
const {chromium}=createRequire(join(ui,'package.json'))('playwright-core')
const [port='8749',run='flame52']=process.argv.slice(2)
const dir=join(here,'../sources/screenshots')
mkdirSync(dir,{recursive:true})
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try {
 const p=await browser.newPage({viewport:{width:1440,height:1080}})
 p.setDefaultTimeout(10000)
 const errors=[]
 p.on('pageerror',error=>errors.push(error.message))
 const button=name=>p.getByRole('button',{name,exact:true})
 await p.goto('http://127.0.0.1:'+port+'/?view=allocations&run='+run)
 await button('full checkpoint').click()
 await button('relay allocation').click()
 const graph=p.locator('.av-flame')
 await graph.waitFor()
 const flame=graph.locator('.av-fire')
 const cells=flame.locator('button')
 const shot=async name=>{await graph.screenshot({path:join(dir,name+'.png')})}
 for (const mode of ['Anonymous mmap','File mmap',...(run!=='stack51'?['Native RAM']:[])]) {
  await button(mode).click()
  const result=await cells.evaluateAll(items=>items.map(b=>[b.ariaLabel,b.style.bottom,b.style.width]))
  const width=result.reduce((sum,[,bottom,percent])=>sum+(bottom==='23px'?parseFloat(percent):0),0)
  // Percentage widths in CSSOM can round at the sixth significant digit.
  assert.ok(Math.abs(width-100)<=result.length*0.0001)
  console.log(run,mode,result.length,result[0][0],result.filter(r=>r[0].includes(' @ ')).length,'locations')
  if(mode==='Anonymous mmap')await shot(run+'-anonymous')
  if(mode==='Native RAM')await shot(run+'-native')
  if(mode==='File mmap')await shot(run+'-file')
  const frame=flame.locator('button').nth(1)
  await frame.click()
  assert.equal(await button('Reset zoom').isEnabled(),true)
  await button('Up one level').click()
  assert.equal(await button('Reset zoom').isEnabled(),false)
  if (run!=='stack51') {
   const target=flame.locator('button[aria-label*=" @ "]').first()
   await target.focus()
   assert.match(await graph.locator('.av-read').innerText(),/\.[a-z]+:[1-9]/)
   await target.press('Enter')
   await button('Reset zoom').click()
  }
 }
 if(run!=='stack51'){
  const search=p.getByLabel('Filter stacks')
  await search.fill('no-such-allocation')
  await graph.getByText(/No matching calls/).waitFor()
  await search.fill('code_range.h')
  await graph.locator('.match').first().waitFor()
  await graph.locator('.match').first().focus()
  assert.match(await graph.locator('.av-read').innerText(),/code_range.h/)
  await shot(run+'-source')
  await search.fill('')
  if(run==='deep52'){
    await button('Show nearest 18').click()
    await button('Show full stacks').click()
    await search.fill('html_document_parser.cc')
    await graph.locator('.match').first().focus()
    await shot(run+'-parser')
  }
 }
 await button('tasks allocation').click()
 await button('stopped checkpoint').click()
 assert.equal(await button('tasks allocation').count(),0)
 await button('relaunch checkpoint').click()
 assert.match(await p.locator('.av-inspect').innerText(),/Epoch 9/)
 await p.setViewportSize({width:390,height:844})
 await button('desktop_notes allocation').click()
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
 assert.deepEqual(errors,[])
 console.log('Zoom, source, epoch and viewport checks passed')
} finally {await browser.close()}

import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {writeFile,unlink} from 'node:fs/promises'
import {strict as assert} from 'node:assert'
const require=createRequire('/home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/package.json')
const {chromium}=require('playwright-core')
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome'})
const host='http://127.0.0.1:8844'
const page=await browser.newPage({viewport:{width:1440,height:900}})
const errors=[]
page.on('pageerror',e=>errors.push(e.message))
page.on('request',r=>{if(!r.url().startsWith(host+'/'))errors.push('external')})
page.on('response',r=>{if(r.status()>=400)errors.push('status '+r.status()+' '+r.url())})
const path=resolve(import.meta.dirname,'../../sources/local','live-check-'+process.pid+'.png')
try {
  await page.goto(host)
  await page.waitForFunction(()=>document.querySelector('.canvas img')?.naturalWidth>0)
  await page.waitForFunction(()=>document.querySelectorAll('.list img').length>3)
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('.list img')).slice(0,6).every(img=>img.naturalWidth>0))
  await page.screenshot({path:'dist/desktop.png'})
  await page.locator('select').selectOption('GENODE-042')
  await page.waitForFunction(()=>document.querySelector('.headline small')?.textContent.includes('GENODE-042'))
  const before=await page.locator('.canvas img').getAttribute('src')
  const shot=await page.locator('.canvas img').screenshot()
  await writeFile(path,shot,{flag:'wx'})
  try{
    await page.waitForFunction(name=>document.querySelector('.filename')?.textContent.includes(name),path.split('/').at(-1),{timeout:12000})
    const updated=await page.locator('.canvas img').getAttribute('src')
    assert.notEqual(before,updated)
    await page.getByTitle('Older').click()
    assert.notEqual(updated,await page.locator('.canvas img').getAttribute('src'))
  } finally {await unlink(path)}
  console.log('Capture updates and previous image passed')
  await page.locator('select').selectOption('')
  await page.getByRole('button',{name:/Documents/}).click()
  await page.locator('input').fill('GENODE-044 intern')
  await page.waitForFunction(()=>document.querySelector('article h1')?.textContent.includes('Intern guide'))
  await page.screenshot({path:'dist/docs.png'})
  assert(await page.locator('article table').count()>0)
  assert(await page.locator('article pre').count()>0)
  assert.equal(await page.locator('article script').count(),0)
  const id=await page.locator('article').evaluate(el=>el.querySelector('h1').id)
  console.log('Rendered article, tables and code',id)
  await page.getByRole('button',{name:/Screenshots/}).click()
  await page.waitForFunction(name=>!document.body.innerText.includes(name),path.split('/').at(-1),{timeout:12000})
  await page.setViewportSize({width:390,height:844})
  await page.waitForFunction(()=>document.querySelector('.canvas img')?.naturalWidth>0)
  await page.screenshot({path:'dist/mobile.png'})
  assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth))
  console.log('No horizontal overflow on mobile')
  assert.deepEqual(errors,[])
  console.log('No external requests or page errors')
} finally {await browser.close()}

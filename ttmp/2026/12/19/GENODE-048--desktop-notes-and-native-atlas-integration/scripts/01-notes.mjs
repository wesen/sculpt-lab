import {createRequire} from 'node:module'
import {resolve,join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const [shared, binary, directory, out] = process.argv.slice(2)
const {records} = await import(pathToFileURL(join(shared,'02-records.mjs')))
const workspace = resolve('repos/gems/experiments/workspace')
const require = createRequire(workspace + '/package.json')
const {chromium} = require('playwright-core')
const pkg = JSON.parse(readFileSync(join(out,'desktop_notes.json')))
assert.equal(pkg.document,true)
assert.equal(pkg.database,'private')
assert.deepEqual(Object.keys(pkg.exports),['quick'])
const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
const errors = [], badges = []
let api, service, page, maxPage=0, maxRecords=0
async function open() {
  api = records(binary,directory,'fleet -> desktop_notes -> call')
  await api.query(pkg.schema,{},true)
  service = new Function(pkg.service)()({...api,badge:async n=>{badges.push(n);return {}}})
  await service.snapshot()
  page = await browser.newPage({viewport:{width:800,height:750},colorScheme:'light'})
  page.setDefaultTimeout(5000)
  page.on('pageerror',e=>{errors.push(String(e));console.log(String(e))})
  page.on('console',msg=>console.log(msg.text()))
  await page.exposeFunction('request', async message => {
    const {op,target,payload} = JSON.parse(message)
    assert.equal(op,'relay')
    assert.equal(target,'notes')
    const result = JSON.stringify({value:await service.notes(payload)})
    maxPage = Math.max(maxPage,Buffer.byteLength(result),Buffer.byteLength(message))
    assert(maxPage < 32768)
    return result
  })
  await page.addInitScript(()=>{
    window.genode={log:console.log,request:msg=>window.request(msg).then(s=>genode.onstate('state',s))}
  })
  await page.goto(pathToFileURL(join(out,'notes.html')).href)
  await page.waitForFunction(()=>!!window.notesChanged)
}
async function stop() {
  await page.close()
  maxRecords=Math.max(maxRecords,api.largest())
  api.close()
}
async function check(total,unread) {
  await page.waitForFunction(([total,unread])=>Number(document.querySelector('#total').textContent)===total &&
    Number(document.querySelector('#unread').textContent)===unread && document.querySelector('#list').children.length,
    [total,unread])
  assert.equal(badges.at(-1),unread)
}
async function add(body) {
  await page.fill('#text',body)
  await page.press('#text','Control+Enter')
}
async function shot(name) {
  await page.screenshot({path:join(out,name+'.png'),fullPage:true})
}
try {
  await open()
  await check(0,0)
  await assert.rejects(service.notes({op:'action',name:'add',text:'   '}),/needs text/)
  await assert.rejects(service.notes({op:'action',name:'deleteAll'}),/confirm/)
  await add('Plan the Atlas field test\nCapture the tray before and after a worker restart.')
  await check(1,1)
  await page.click('#readall')
  await check(1,0)
  assert.equal(service.methods.quick(null),1)
  await page.evaluate(()=>genode.onstate('changed',''))
  await page.waitForSelector('body.quick')
  await page.fill('#text','Confirm that Ctrl+Enter also saves a quick note.')
  await shot('notes-quick')
  await page.press('#text','Control+Enter')
  await check(2,1)
  await page.selectOption('#template','meeting')
  await check(3,2)
  await page.click('#import')
  await page.fill('#content','Release checklist\nKeep the database volume attached for the second boot.')
  await page.click('#apply')
  await check(4,3)
  await page.click('#import')
  await page.setInputFiles('#input',{name:'plan.md',mimeType:'text/markdown',buffer:Buffer.from('Review the daily log')})
  await check(5,4)
  await shot('notes-list')
  await page.click('#export')
  const exported = await page.inputValue('#content')
  assert(exported.startsWith('- Plan the Atlas field test'))
  assert(exported.includes('- Meeting notes'))
  assert(exported.endsWith('- Review the daily log\n'))
  await page.click('#archive')
  await page.waitForSelector('#transfer-title:text("revision 1")')
  await shot('notes-export')
  await page.click('#cancel')
  await page.locator('.open').first().click()
  await page.waitForSelector('body.single')
  assert.equal(await page.textContent('#single-text'),'Review the daily log')
  await page.click('#back')
  await page.evaluate(()=>{
    const dataTransfer = new DataTransfer()
    dataTransfer.setData('text/plain','Dropped text')
    document.dispatchEvent(new DragEvent('drop',{dataTransfer}))
  })
  await check(6,5)
  for (const text of ['\u0001'.repeat(2000),'\u0002'.repeat(2000),'月🌗'.repeat(700)]) {
    await service.notes({op:'action',name:'add',text})
  }
  await stop()
  await open()
  await check(9,8)
  await page.click('#import')
  await page.click('#archive')
  await page.waitForSelector('#transfer-title:text("Saved notes.md")')
  assert.equal(await page.inputValue('#content'),exported)
  await page.click('#cancel')
  assert.throws(()=>service.notes({op:'file',payload:{kind:'file',path:'foreign.md',op:'read'}}),/private/)
  const bodies=await page.locator('#list .text').allTextContents()
  assert(bodies.includes('\u0001'.repeat(2000)))
  assert(bodies.includes('月🌗'.repeat(700).slice(0,2000)))
  await page.click('#readall')
  await check(9,0)
  await stop()
  await open()
  await check(9,0)
  await page.click('#delete')
  await page.click('#cancel')
  await check(9,0)
  await page.click('#delete')
  await page.click('#apply')
  await check(0,0)
  await stop()
  await open()
  await check(0,0)
  assert.deepEqual(errors,[])
  console.log('PASS',{maxPage,maxRecords,badges})
} finally {
  await browser.close()
  api?.close()
}

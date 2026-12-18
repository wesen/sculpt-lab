// Use the actual service expression and delay delivery to exercise edits in flight.
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {chromium} from 'playwright-core'

const source=await readFile('dist/notes/service.js','utf8')
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try {
  const p=await browser.newPage({viewport:{width:800,height:768}})
  const errors=[]
  p.on('pageerror',e=>errors.push(String(e)))
  await p.addInitScript(()=>{
    window.sent=[]
    window.genode={request:raw=>sent.push(raw),log:console.log}
  })
  await p.goto(pathToFileURL(resolve('dist/notes/index.html')).href)
  const deliver=reply=>p.evaluate(text=>genode.onstate('state',text),reply[1])
  const take=()=>p.evaluate(()=>sent.shift())
  async function start(boot,record=''){
    const receive=(0,eval)(source)
    receive('boot',boot)
    await deliver(receive('restore',record))
    await deliver(receive('request',await take()))
    return text=>receive('request',text)
  }
  const field=p.getByRole('textbox')
  const save=p.getByRole('button',{name:'Save'})
  const status=p.getByRole('status')
  let submit=await start('a')
  await field.fill('first')
  await save.click()
  const first=submit(await take())
  assert.equal(await save.isDisabled(),true)
  await field.fill('') // edited back to the old value while the save was in flight
  await deliver(first)
  assert.equal(await field.inputValue(),'')
  assert.equal(await status.textContent(),'Unsaved changes')
  await field.fill('second')
  await save.click()
  const second=submit(await take())
  await deliver(first)
  assert.equal(await save.isDisabled(),true)
  // Service exited after replacing the file without replying.
  submit=await start('b',second[1])
  assert.equal(await status.textContent(),'Saved')
  await field.fill('third')
  await save.click()
  await take()
  // This time the service stopped before replacement.
  submit=await start('c',second[1])
  assert.equal(await field.inputValue(),'third')
  assert.match(await p.getByRole('alert').innerText(),/restarted/)
  await save.click()
  await deliver(submit(await take()))
  assert.equal(await status.textContent(),'Saved')
  await field.fill('界'.repeat(1400))
  assert.equal(await save.isDisabled(),true)
  await p.getByRole('button',{name:'Reload'}).click()
  assert.equal(await field.inputValue(),'third')
  assert.deepEqual(errors,[])
  console.log('PASS view: pending edits, delayed ack, reconnect before/after save, capacity, reload')
} finally {await browser.close()}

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
const field=name=>p.getByLabel(name,{exact:true})
const button=name=>p.getByRole('button',{name,exact:true})
const wait=async(revision)=>p.getByText('Revision '+revision,{exact:true}).waitFor()
const screenshot=name=>p.screenshot({path:dir+'/'+name+'.png'})
const notes=[
  ['Prototype','Session routes','The editor talks to one application service. The storage component owns the SQLite connection.'],
  ['Lab journal','A shared workspace','Two views are open.\n\nThe first runs inside Atlas. The second is a browser on the host. Both use the same notebook.\n\nNext experiment\nMeasure how quickly a saved revision reaches the other view.']
]
async function save(){
  await button('Save').click()
  await p.getByText('Saved',{exact:true}).waitFor()
}
try{
  await p.goto('http://127.0.0.1:8080/')
  await field('Body').waitFor()
  if(process.argv[2]==='seed'){
    for(const [folder,title,body] of notes){
      await button('New note').click()
      await field('Folder').fill(folder); await field('Title').fill(title)
      await field('Body').fill(body)
      await save()
      console.log('Created',title)
    }
    await field('Search').fill('connection')
    await p.locator('nav button').filter({hasText:'Session routes'}).waitFor()
    await p.waitForFunction(()=>document.querySelectorAll('nav button').length===1)
    await screenshot('search')
    await field('Search').fill('')
    await p.locator('nav button').filter({hasText:'A shared workspace'}).waitFor()
    await screenshot('host')
    console.log('Search passed')
  }else if(process.argv[2]==='edit'){
    await wait(1)
    await field('Body').fill(notes[1][2]+'\n\nRemote save confirmed.')
    await save();await wait(2)
    console.log('Remote save r2')
  }else{
    await wait(3)
    assert.match(await field('Body').inputValue(),/Atlas edit/)
    await screenshot('synced')
    console.log('Atlas edit visible on host at r3')
  }
}finally{await browser.close()}

// Real Studio document and service bundles. Model the guest transport to delay one ack.
import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
import {readFileSync} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import assert from 'node:assert/strict'
const ws=resolve('repos/gems/experiments/workspace')
const {chromium}=createRequire(ws+'/package.json')('playwright-core')
const out=resolve(dirname(fileURLToPath(import.meta.url)),'../sources/local')
const packages={}
for(const id of ['notebook','indexer','tasks','files','monitor','web','console']){
  const path=out+'/'+id+'.json'
  execFileSync('node',['studio/build.mjs','studio/apps/'+id,path],{cwd:ws,stdio:'inherit'})
  packages[id]=JSON.parse(readFileSync(path,'utf8'))
}
function service(p,other={}){
  const db=new DatabaseSync(':memory:')
  db.exec(p.schema)
  return new Function(p.service)()({...other,async query(sql,args={}){
    const row=db.prepare(sql).get(...(sql.includes('?1')?[{'1':JSON.stringify(args)}]:[]))
    return row?JSON.parse(Object.values(row)[0]):null
  }})
}
const index=service(packages.indexer)
const notes=service(packages.notebook,{rpc:(id,name,arg)=>index.methods[name](arg)})
const tasks=service(packages.tasks)
const web=service(packages.web,{rpc:(id,name,arg)=>({tasks,notebook:notes})[id].methods[name](arg)})
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
const page=await browser.newPage({viewport:{width:800,height:768}})
page.on('pageerror',e=>console.error(e))
let unblock,revision=0
try{
  await page.exposeFunction('exchange',async text=>{
    const r=JSON.parse(text)
    if(r.op==='act'){
      await notes.actions[r.method](r.args)
      if(!revision++)await new Promise(done=>{unblock=done})
    }
    return JSON.stringify({...packages.notebook,independent:true,instance:1,generation:revision,state:await notes.snapshot()})
  })
  await page.addInitScript(()=>{
    window.genode={log:()=>{},request:t=>window.exchange(t).then(r=>genode.onstate('state',r))}
  })
  await page.goto('file://'+ws+'/dist/studio/index.html')
  await page.evaluate(()=>genode.onstate('changed','0'))
  await page.getByLabel('Title',{exact:true}).fill('Field notes')
  await page.getByLabel('Document text').fill('Violet station')
  for(let i=0;!unblock&&i<300;i++)await page.waitForTimeout(100)
  assert.ok(unblock)
  await page.getByLabel('Document text').fill('Violet station at noon')
  unblock()
  await page.getByText('Saved · revision 2').waitFor()
  const doc=JSON.parse(await notes.methods.read(1))
  assert.equal(doc.body,'Violet station at noon')
  assert.equal(JSON.parse(await notes.methods.summary()).total,1)
  await assert.rejects(notes.methods.save(JSON.stringify({...doc,revision:1})),/revision/)
  await notes.background()
  await page.getByLabel('Full-text search').fill('violet')
  await page.getByRole('button',{name:'Search',exact:true}).click()
  await page.getByText('Matches · violet').waitFor()
  await page.getByRole('button',{name:'Field notes'}).waitFor()
  await page.screenshot({path:out+'/host-notebook.png'})
  await notes.methods.save(JSON.stringify({...doc,body:'Jasmine'}))
  await notes.background()
  assert.deepEqual(JSON.parse(await notes.methods.search('violet')),[])
  assert.equal(JSON.parse(await notes.methods.search('Jasmine')).length,1)
  await tasks.methods.add('Verify search')
  await tasks.methods.toggle(1)
  assert.deepEqual(await web.snapshot(),{tasks:{total:1,done:1},notebook:{total:1,pending:0}})
  console.log('PASS real React autosave, typing during acknowledgement, conflict, FTS update, task completion and web projection')
}finally{await browser.close()}

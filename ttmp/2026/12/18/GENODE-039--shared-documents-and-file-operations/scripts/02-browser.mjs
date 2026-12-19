// Real compiled Studio service/view bundles, with an in-memory transport and
// simulated Records text. The native and guest tests cover the storage path.
import {createRequire} from 'node:module'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
import {readFileSync,mkdirSync} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import assert from 'node:assert/strict'
const ws=resolve('repos/gems/experiments/workspace')
const {chromium}=createRequire(ws+'/package.json')('playwright-core')
const out=resolve(dirname(fileURLToPath(import.meta.url)),'../sources/local')
mkdirSync(out,{recursive:true})
const files=new Map(), services={}, packages={}, pages={}
const db=new DatabaseSync(':memory:')
const api={
  async readFile(name){
    if(!files.has(name))throw Error('missing document')
    return files.get(name)
  },
  async writeFile(name,body,expected){
    if((files.get(name)??null)!==expected)throw Error('document changed')
    files.set(name,body)
    return Buffer.byteLength(body)
  },
  async query(sql,args={}){
    const row=db.prepare(sql).get(...(sql.includes('?1')?[{'1':JSON.stringify(args)}]:[]))
    return row?JSON.parse(Object.values(row)[0]):null
  },
  async list(path){
    assert.equal(path,'/data/Documents')
    return Array.from(files,([name,body])=>({name,size:Buffer.byteLength(body),directory:false}))
  },
  async rpc(id,method,arg){
    const result=await services[id].methods[method](arg)
    await notify(id)
    return result
  }
}
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
const notify=id=>pages[id].evaluate(()=>genode.onstate('changed','0'))
const button=(page,name)=>page.getByRole('button',{name,exact:true})
const area=p=>p.getByLabel('Shared text')
const failures=[]
try{
  for(const id of ['notebook','files']){
    const path=out+'/'+id+'.json'
    execFileSync('node',['studio/build.mjs','studio/apps/'+id,path],{cwd:ws,stdio:'inherit'})
    const p=packages[id]=JSON.parse(readFileSync(path,'utf8'))
    if(p.schema)db.exec(p.schema)
    const svc=services[id]=new Function(p.service)()(api)
    const page=pages[id]=await browser.newPage({viewport:{width:800,height:768}})
    page.on('pageerror',e=>{console.error(e);failures.push(e)})
    await page.exposeFunction('exchange',async text=>{
      const r=JSON.parse(text)
      if(r.op==='act')await svc.actions[r.method](r.args)
      return JSON.stringify({...p,independent:true,instance:1,generation:0,state:await svc.snapshot()})
    })
    await page.addInitScript(()=>{
      window.genode={log:()=>{},request:t=>window.exchange(t).then(r=>genode.onstate('state',r))}
    })
    await page.goto('file://'+ws+'/dist/studio/index.html')
    await notify(id)
  }
  const {files:f,notebook:n}=pages
  const name='Field journal.md'
  await n.getByLabel('Document text').fill('Unsaved private draft')
  await button(f,'New file').click()
  await f.getByLabel('File name').fill(name)
  await area(f).fill('🌙'.repeat(513))
  assert.ok(await button(f,'Create').isDisabled())
  await area(f).fill('First draft')
  await button(f,'Create').click()
  await button(f,'Close').click()
  assert.equal(files.get(name),'First draft')
  await f.screenshot({path:out+'/host-files.png'})
  await button(f,'Notebook ↗').click()
  await area(n).waitFor()
  assert.equal(await area(n).inputValue(),'First draft')
  await button(f,name).click()
  await area(f).fill('Local edit')
  await area(n).fill('Revised in Notebook · β')
  await button(n,'Save').click()
  await button(n,'Close').waitFor()
  assert.equal(files.get(name),'Revised in Notebook · β')
  await n.screenshot({path:out+'/host-notebook.png'})
  await button(f,'Save').click()
  await f.getByText(/document changed/).waitFor()
  assert.equal(await area(f).inputValue(),'Local edit')
  await button(f,'Discard & reload').click()
  await button(f,'Close').waitFor()
  assert.equal(await area(f).inputValue(),files.get(name))
  await button(n,'Close').click()
  assert.equal(await n.getByLabel('Document text').inputValue(),'Unsaved private draft')
  assert.equal(JSON.parse(await services.notebook.methods.summary()).total,0)
  await button(f,'Close').click()
  assert.equal(await services.files.methods.write(JSON.stringify({name:'Note.txt',body:'Plain',expected:null})),5)
  assert.equal(await services.files.methods.open('Note.txt'),'files')
  assert.equal((await services.files.snapshot()).shared.body,'Plain')
  assert.deepEqual(failures,[])
  console.log('PASS new file, byte limit, Markdown association, Notebook edit, stale draft preservation, reload, private draft, .txt route')
}finally{await browser.close()}

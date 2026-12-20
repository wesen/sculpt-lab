// Render the footprint board with Slop's actual browser and query libraries.
// The private store is not needed. Only local, aggregate event exports are loaded.
import {DatabaseSync} from 'node:sqlite'
import {readFileSync, readdirSync, mkdirSync} from 'node:fs'
import {join, resolve, dirname} from 'node:path'
import {createRequire} from 'node:module'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'

const here=dirname(fileURLToPath(import.meta.url))
const day=resolve(here,'../../../18')
const req=createRequire(join(day,readdirSync(day).find(f=>f.startsWith('GENODE-013--')),'scripts/console/package.json'))
const {chromium}=req('playwright-core')
const tap=resolve(process.argv[2],'apps/tap')
const trials=resolve(here,'../..',readdirSync(resolve(here,'../..')).find(f=>f.startsWith('GENODE-054--')),'sources')
const paging=process.argv[3]==='first-touch'
const running=paging || process.argv[3]==='running-heaps'
const parent=resolve(here,'../..')
const current=running?join(parent,readdirSync(parent).find(f=>f.startsWith(paging?'GENODE-056--':'GENODE-055--')),'sources'):null
const folder=join(running?current:trials,'screenshots')
const read=f=>readFileSync(f,'utf8')
const db=new DatabaseSync(':memory:')
db.exec(read(join(tap,'sql/001_events.sql')))
const insert=db.prepare('insert into events(ts,run,source,type,data) values(?,?,?,?,?)')
for (const dir of (running?[current]:[resolve(here,'../sources'),trials]))
  for (const name of readdirSync(dir).filter(x=>x.endsWith('.ndjson')))
    for (const line of read(join(dir,name)).trim().split('\n')) {
      const e=JSON.parse(line)
      insert.run(0,e.run,'genode',e.type,JSON.stringify(e.data))
    }
mkdirSync(folder,{recursive:true})
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try {
 for (const [id,file] of (paging?[['first-touch',join(current,'../scripts/11-board.js')]]:running?[['running-heaps',join(current,'../scripts/08-board.js')]]:[['fleet-footprint',join(here,'07-board.js')]])) {
    if (process.argv[3] && process.argv[3]!==id) continue
    const p=await browser.newPage({viewport:{width:1440,height:1000}})
    const errors=[]
    p.on('pageerror',e=>errors.push(String(e)))
    await p.setContent('<main id="board" class="board"></main>')
    await p.addStyleTag({path:join(tap,'style.css')})
    for (const file of ['verbs/lib/core.js','verbs/lib/dsl.js','verbs/lib/contract.js','verbs/lib/view.js','js/render.js'])
      await p.addScriptTag({path:join(tap,file)})
    const show=async (app,detail)=>{
      const queries=await p.evaluate(({source,app,detail,running,paging})=>{
        const scope=TapDSL.create({})
        const idParams=(app,detail)=>paging?{stage:detail}:running?{trial:app,checkpoint:detail}:{app,detail}
        window.ir=scope.evaluateBoard(source).build({params:idParams(app,detail)})
        return Object.entries(ir.queries).map(([id,q])=>[id,q.sql,q.args])
      },{source:read(file),app,detail,running,paging})
      const data={}
      for (const [key,sql,args] of queries) {
        data[key]=db.prepare(sql).all(...args)
        assert.ok(data[key].length,key+' empty for '+app)
      }
      if (paging) {
        const grants=Object.values(data).find(rows=>"touched" in rows[0])
        assert.equal(grants.length,detail==="held" ? 5 : 6)
        assert.equal(grants.find(r=>r.view==="tasks")?.epoch,({first:4,held:undefined,repeat:9,full:4})[detail])
        console.log(detail,grants.length,"windows")
      }
      await p.evaluate(data=>{
        const host=document.getElementById('board')
        host.replaceChildren()
        new TapRender.BoardRender(host,{ir:window.ir,data,extra:{}}).mount()
      },data)
      assert.equal(await p.locator('.empty,.board-err,.panel-error').count(),0)
    }
    if(paging) {
      for (const stage of ['first','held','repeat','full']) await show('tables56',stage)
    } else if(running) {
      for (const checkpoint of ['held','repeat','full'])
        for (const trial of ['native55','view55','apps55']) await show(trial,checkpoint)
    } else for (const detail of ['probe53','share53','stage54'])
     for (const app of ['indexer','desktop_notes','files','notebook','tasks','monitor','relay','vault']) await show(app,detail)


    assert.ok(await p.locator('.panel-body').count()>0)
    assert.deepEqual(errors,[])
    await p.locator('#board').screenshot({path:join(folder,id+'.png')})
    console.log(id,'all apps, panels',await p.locator('.panel-body').count(),'heat cells',await p.locator('rect.cell').count())
    await p.close()
 }
} finally {
 await browser.close()
 db.close()
}

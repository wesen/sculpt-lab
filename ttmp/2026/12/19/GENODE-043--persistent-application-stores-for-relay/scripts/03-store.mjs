import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {runInNewContext} from 'node:vm'
import assert from 'node:assert/strict'
import {records} from './02-records.mjs'

const [slop, binary, directory] = process.argv.slice(2)
const workspace = resolve('repos/gems/experiments/workspace')
const require = createRequire(workspace + '/package.json')
const {chromium} = require('playwright-core')
const {transformSync} = require('esbuild')
const relay = workspace + '/studio/relay/'
const load = name => readFileSync(relay+name,'utf8')
const worker = transformSync(load('store.ts'), {loader:'ts',format:'cjs'}).code
const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
let api
let page
let requests = 0, maxPage = 0
async function open() {
  api = records(binary,directory,'fleet -> relay -> call')
  await api.query(load('schema.sql'),{},true)
  const context = {module:{exports:{}}}
  runInNewContext(worker, context)
  const store = context.module.exports.createStore(api)
  page = await browser.newPage()
  page.on('console', message => console.log(message.text()))
  await page.exposeFunction('relayCall',async (name,r) => {
    assert.equal(name,'store')
    requests++
    const reply = await store(r)
    maxPage = Math.max(maxPage,Buffer.byteLength(JSON.stringify(r)),Buffer.byteLength(JSON.stringify(reply)))
    assert(maxPage < 32768)
    return reply
  })
  await page.addScriptTag({content:load('store.js')})
  for (const name of ['docs','store']) await page.addScriptTag({path:slop+'/apps/relay/js/'+name+'.js'})
  await page.evaluate(async () => {
    Object.assign(window,{uid:()=>'p',lastLine:()=>'',touch(){},emit(){},toast:console.error})
    if (!await ST.init(relayStore)) throw Error('store unavailable')
  })
  return store
}
try {
  const store = await open()
  const first = await page.evaluate(async () => {
    const {db,files} = relayStore
    const chat = {id:'a', type:'chat', title:'Atlas', msgs:[]}
    const msg = {n:0,role:'assistant',status:'streaming',branches:[[{t:'text',md:'漢字🌗'.repeat(7000)}]]}
    chat.msgs.push(msg)
    const app = {type:'artifact',id:'t',versions:[{code:'1'},{code:'2'}]}
    await Promise.all([ST.saveChat(chat),ST.saveMsg(chat,msg),ST.saveObj(app),ST.saveCode(app,1,'1'),ST.saveCode(app,2,'2'),
      ST.save(ST.path('meta','workspace'),{v:1,focus:'a'})])
    const canvas = document.createElement('canvas')
    const im = {type:'image', id:'image', src:canvas.toDataURL('image/png')}
    await ST.uploadImage(im)
    await Promise.all(ST.queues.values())
    await db.commit([{path:ST.path('msgs','b.0'),data:{chat:'b',n:0}},
      {path:ST.path('chats','b'),data:{updated:0}}, {path:ST.path('chats','b','nested','c'),data:{updated:5}}])
    const escaped = String.fromCharCode(1).repeat(4096)
    await files.write('exports/control.txt',escaped)
    if (await files.read('exports/control.txt') !== escaped) throw Error('escaped transport')
    const file = 'exports/Atlas 🌗.html'
    const one = await files.write(file,'𐐀'.repeat(6000))
    const two = await files.write(file,'v2')
    await files.restore(file,one)
    const doc = db.doc(ST.path('code','t.3'))
    const big = {a:'x'.repeat(262144-8)}
    await doc.set(big)
    if (JSON.stringify((await doc.get()).data()) !== JSON.stringify(big)) throw Error('maximum doc')
    await doc.delete()
    return {asset:im.asset,src:im.src,file,one,two}
  })
  const key = 'data/users/local/relay/chats/a'
  const write = payload => store({op:'write',kind:'docs',part:JSON.stringify(payload),n:0,last:true})
  await assert.rejects(write([{path:key,data:null},{path:'data/users/foreign/relay/chats/a',data:{}}]),/scope/)
  // Force SQLite to abort after the first member. The earlier delete must roll back.
  await api.query("CREATE TRIGGER fail_write BEFORE INSERT ON relay_docs WHEN NEW.path LIKE '%/abort' BEGIN SELECT RAISE(ABORT,'rollback test'); END",{},true)
  await assert.rejects(write([{path:key,data:null},{path:key+'/nested/abort',data:{}}]),/SQL failure/)
  await api.query('DROP TRIGGER fail_write',{},true)
  await assert.rejects(store({op:'restore',path:'../x',revision:first.one}),/segment/)
  await assert.rejects(store({op:'restore',path:'other',revision:first.one}),/missing revision/)
  await store({op:'write',kind:'file',path:first.file,n:0,last:false,part:'unpublished'})
  await assert.rejects(store({op:'write',kind:'file',path:first.file,n:2,last:true,part:'bad sequence'}),/sequence/)
  assert.equal((await store({op:'doc',path:key,n:0})).path,key)
  console.log('initial', {requests,maxPage,maxSdk:api.largest()})
  api.close()
  await page.close()
  const other = records(binary,directory,'fleet -> desktop_notes -> call')
  try {
    await other.query(load('schema.sql'),{},true)
    assert.equal(await other.query('SELECT count(*) FROM relay_docs'),0)
  } finally {other.close()}
  const after = await open()
  await assert.rejects(after({op:'write',kind:'file',path:first.file,n:1,last:true,part:'stale'}),/sequence/)
  const restored = await page.evaluate(async first => {
    const {db, files, assets} = relayStore
    const {workspace,chats,objs} = await ST.loadAll()
    await ST.loadMsgs(chats[0])
    const app = objs.find(o=>o.type==='artifact')
    const msg = chats[0].msgs[0]
    return {
      title:chats[0].title, focus:workspace.focus, chats:chats.map(c=>c.id), count:chats[0].msgs.length,
      status:msg.status, unicode:msg.branches[0][0].md==='漢字🌗'.repeat(7000),
      versions:await Promise.all([ST.loadCode(app,0),ST.loadCode(app,1)]),
      asset:assets.url(first.asset)===first.src, current:(await files.read(first.file))==='𐐀'.repeat(6000),
      old:await files.read(first.file,first.two), deleted:!(await db.doc(ST.path('code','t.3')).get()).exists
    }
  },first)
  assert.deepEqual(restored,{title:'Atlas',focus:'a',chats:['a','b'],count:1,status:'stopped',unicode:true,
    versions:['1','2'],asset:true,current:true,old:'v2',deleted:true})
  console.log('restored',restored,{requests,maxPage,maxSdk:api.largest()})
  async function probe(stage) {
    await page.addScriptTag({path:fileURLToPath(new URL('./probe.js',import.meta.url))})
    const log = await page.evaluate(async () => {
      window.__relay={ready:true}
      const output=[]
      window.genode={log:t=>output.push(t)}
      await window.test43()
      return output
    })
    assert.deepEqual(log,['G043 '+stage+' docs=2 image=true revisions=2 units=9000'])
    console.log(log[0])
  }
  await probe('write')
  await page.close()
  api.close()
  await open()
  await probe('restore')
} finally {
  await browser.close()
  api?.close()
}

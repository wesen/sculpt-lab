// Build a single offline page from the published CSV and the same React graph.
import {createRequire} from 'node:module'
import {execFileSync} from 'node:child_process'
import {dirname,join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {readdirSync,writeFileSync,mkdirSync,statSync} from 'node:fs'
import assert from 'node:assert/strict'
const here=dirname(fileURLToPath(import.meta.url))
const day=resolve(here,'../../../18')
const ui=join(day,readdirSync(day).find(k=>k.startsWith('GENODE-013--')),'scripts/console')
const req=createRequire(join(ui,'package.json'))
const {build}=req('esbuild')
const run=process.argv[2]||'deep52'
assert.ok(['flame52','deep52'].includes(run))
const csv=resolve(here,'../sources',run+'-stacks.csv')
// Source stacks are a subset of the CSV plus JSON escaping.
const payload=execFileSync('python3',['-B',join(here,'17-export-stacks.py'),run,'--viewer'],
 {maxBuffer:2*statSync(csv).size,encoding:'utf8'})
assert.equal(Object.keys(JSON.parse(payload)).length,6)
const contents=`
 import {createRoot} from 'react-dom/client'
 import {useState} from 'react'
 import './main.css'
 import {Flame} from './allocations'
 const data=JSON.parse(document.getElementById('calls').textContent)
 function Viewer(){
  const [app,choose]=useState('relay')
  return <main className="wrap av"><div className="intro">
   <div><div className="kicker">SCULPT / ${run} / FIRST FRAME</div><h1>Allocation stacks</h1></div>
   <select aria-label="Application" value={app} onChange={e=>choose(e.target.value)}>
    {Object.keys(data).map(k=><option key={k} value={k}>{k.replaceAll('_',' ')}</option>)}
   </select></div>
   <Flame key={app} calls={data[app]} app={app}/>
  </main>
 }
 createRoot(document.getElementById('root')).render(<Viewer/>)`
const bundle=await build({stdin:{contents,resolveDir:ui,loader:'tsx'},bundle:true,jsx:'automatic',outdir:here,minify:true,write:false})
const part=ext=>bundle.outputFiles.find(f=>f.path.endsWith(ext)).text
const dir=resolve(here,'../sources/local')
mkdirSync(dir,{recursive:true})
const file=join(dir,run+'.html')
writeFileSync(file,`<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Sculpt allocation stacks</title>
<style>${part('.css')}</style><div id="root"></div>
<script type="application/json" id="calls">${payload.replaceAll('<','\\u003c')}</script>
<script>${part('.js')}</script></html>`)
console.log('Offline graph',file)
if(process.argv.includes('--test')){
 const {chromium}=req('playwright-core')
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
 try{
  const p=await browser.newPage({offline:true})
  p.setDefaultTimeout(10000)
  const errors=[]
  p.on('pageerror',e=>errors.push(String(e)))
  await p.goto('file://'+file)
  for(const app of Object.keys(JSON.parse(payload))){
    await p.getByLabel('Application').selectOption(app)
    await p.getByRole('button',{name:'Native RAM',exact:true}).click()
    assert.ok(await p.locator('.av-fire button').count())
    assert.match(await p.locator('.av-fire').innerText(),/Private raster/)
  }
  assert.deepEqual(errors,[])
  console.log('Offline graph verified in all six applications')
 } finally {await browser.close()}
}

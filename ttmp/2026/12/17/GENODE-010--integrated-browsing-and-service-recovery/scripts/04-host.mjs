// Run from the prepared Genode root with node path/to/04-host.mjs NAME.
// No existing profiles, saved accounts, cookie inspection or request dumps.
import { createRequire } from 'node:module'
import { writeFile, mkdir } from 'node:fs/promises'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
const experiment = resolve('repos/gems/experiments/workspace/package.json')
const { chromium } = createRequire(experiment)('playwright-core')
const output = resolve(dirname(fileURLToPath(import.meta.url)), '../sources')
const frames = resolve(output, 'screenshots')
const name = process.argv[2]
if (!name || !/^[a-z0-9-]+$/.test(name)) throw Error('Expected a new capture label')
await mkdir(frames, { recursive: true })
const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
// Measured framebuffer content areas, excluding native controls.
const sizes = {web:{width:1024, height:932}, falkon:{width:1476,height:768}}
const viewport = sizes[process.argv[3] ?? 'web']
const report = {browser:browser.version(), viewport, shots:[]}
const sites = {
  amazon: 'https://www.amazon.com/',
  item: 'https://www.amazon.com/dp/B0BDLHMQ9C',
  wiki: 'https://en.wikipedia.org/wiki/Microkernel',
  control: 'http://127.0.0.1:35041/'
}
const count = (bag, key) => { bag[key] = (bag[key] || 0) + 1 }
try {
  for (const [site, url] of Object.entries(sites)) {
    const page = await browser.newPage({viewport, deviceScaleFactor:1})
    const begun = performance.now()
    const counts = {responses:{}, failure:{}, exceptions:{}, console:{}}
    page.on('pageerror', err => count(counts.exceptions, err.name))
    page.on('console', msg => count(counts.console, msg.type()))
    page.on('response', res => count(counts.responses, res.request().resourceType()+' '+res.status()))
    page.on('requestfailed', req => {
      const code = /net::ERR_\w+/.exec(req.failure()?.errorText ?? '')?.[0] || 'other'
      count(counts.failure, req.resourceType()+' '+code)
    })
    async function snapshot(label) {
      const stats = await page.evaluate(control => {
        const el = sel => document.querySelector(sel)
        const geom = sel => {
          const item = el(sel)
          if (!item) return null
          const {x,y,width,height} = item.getBoundingClientRect()
          const style = getComputedStyle(item)
          return { x,y,width,height, font:style.fontFamily, px:style.fontSize,
                   display:style.display, color:style.color, background:style.backgroundColor }
        }
        const images = [...document.images], visible = images.filter(img=>{
          const r = img.getBoundingClientRect()
          return r.width > 0 && r.height > 0 && r.top < innerHeight && r.left < innerWidth &&
                 r.bottom > 0 && r.right > 0
        })
        const summarize = list => ({count:list.length,
          loaded:list.filter(i=>i.complete && i.naturalWidth).length,
          broken:list.filter(i=>i.complete && !i.naturalWidth).length})
        const boxes = Object.fromEntries(['body','#nav-belt','#twotabsearchtextbox',
          '#nav-search-submit-button','#nav-link-accountList','[data-component-type="s-search-result"]',
          '#firstHeading','.mw-body-content','main','h1','#ping','#result','#number',
          '#binding','#productTitle','#landingImage','#altImages'].map(s=>[s,geom(s)]).filter(([,v])=>v))
        return {origin:location.origin, search:!!el('#twotabsearchtextbox'),
          entries:document.querySelectorAll('[data-component-type="s-search-result"]').length,
          continuation:!![...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='Continue shopping'),
          doc:[document.documentElement.clientWidth,document.documentElement.scrollWidth,
               document.documentElement.scrollHeight], dpr:devicePixelRatio, state:document.readyState,
          scripts:document.scripts.length, stylesheets:document.styleSheets.length,
          image:summarize(images), onscreen:summarize(visible), fonts:document.fonts.status, boxes,
          binding:control ? el('#binding')?.value : undefined,
          pong:control ? el('#number')?.value : undefined}
      }, site==='control')
      const id = name+'-'+site+'-'+label
      const bytes = await page.screenshot({fullPage:false})
      if (bytes.readUInt32BE(16)!==viewport.width || bytes.readUInt32BE(20)!==viewport.height)
        throw Error('Viewport mismatch')
      await writeFile(resolve(frames,id+'.png'), bytes, {flag:'wx'})
      report.shots.push({id, elapsedMs:Math.round(performance.now()-begun),
        ...stats, ...structuredClone(counts)})
      console.log(id, stats.state, stats.doc, stats.onscreen, stats.search, stats.entries, stats.binding, stats.pong)
      return stats
    }
    try {
      await page.goto(url,{waitUntil:'domcontentloaded'})
      // Match the first stable observation interval used with the QEMU page.
      if (site === 'control') await page.locator('#ping:enabled').waitFor()
      else await page.waitForTimeout(12000)
      const state = await snapshot('home')
      if (site==='amazon' && state.search && state.origin==='https://www.amazon.com' &&
          !state.continuation && await page.locator('#twotabsearchtextbox').isVisible()) {
        await page.locator('#twotabsearchtextbox').fill('raspberry pi pico')
        await snapshot('query')
        await page.locator('#twotabsearchtextbox').press('Enter')
        await page.waitForTimeout(12000)
        await snapshot('submitted')
      }
      if (site==='control') {
        await page.locator('#ping').click()
        await page.waitForFunction(prev => {
          const counter = document.querySelector('#number')
          return counter.value !== prev && !document.querySelector('#ping').disabled
        }, state.pong)
        await snapshot('replied')
      }
    } catch (err) {
      // Untrusted error messages can contain URLs. Record only the error kind.
      console.log('Incomplete',site,err.name)
      report.shots.push({site, incomplete:err.name,...structuredClone(counts)})
      try { await snapshot('last') } catch { console.log('No capture',site) }
    } finally { await page.close() }
  }
} finally {
  await browser.close()
  await writeFile(resolve(output,name+'-observations.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'})
}

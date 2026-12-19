// Run from the source root after building the GENODE-013 console.
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {dirname, join, resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {readdirSync} from 'node:fs'
const here=dirname(fileURLToPath(import.meta.url))
const day=resolve(here,'../../../18')
const ui=join(day,readdirSync(day).find(x=>x.startsWith('GENODE-013--')),'scripts/console')
const {chromium}=createRequire(join(ui,'package.json'))('playwright-core')
const [run='trace49',port='8749']=process.argv.slice(2)
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try{
 const p=await browser.newPage({viewport:{width:1440,height:1020}})
 const errors=[]
 p.on('pageerror',err=>errors.push(err.message))
 await p.goto('http://127.0.0.1:'+port)
 const picker=p.getByLabel('Run',{exact:true})
 await picker.selectOption(run)
 await p.getByText('14 children',{exact:false}).waitFor()
 const row=p.locator('.fleet tbody tr')
 assert.equal(await row.count(),9)
 assert.equal(await row.filter({hasText:'retired'}).count(),1)
 assert.match(await p.locator('.fleet').innerText(),/7 peak refs/)
 assert.match(await p.locator('.fleet').innerText(),/pointer/)
 await p.screenshot({path:join(here,'../sources/local/dashboard.png'),fullPage:true})
 await p.locator('.fleet button').filter({hasText:'relay'}).first().click()
 await p.locator('.event').filter({hasText:'Fleet relay start'}).first().waitFor()
 await p.getByRole('button',{name:'Overview',exact:true}).click()
 await p.setViewportSize({width:390,height:844})
 await p.locator('.fleet').waitFor()
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
 await picker.selectOption('phases01')
 await p.getByText('106.34',{exact:false}).first().waitFor()
 assert.equal(await p.locator('.fleet').count(),0)
 assert.deepEqual(errors,[])
 console.log('PASS current sample, epochs, ROM peak refs, input, event jump, mobile width, historic recording')
}finally{await browser.close()}

import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {mkdir} from 'node:fs/promises'
const dir='../../sources/screenshots'
await mkdir(dir,{recursive:true})
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try{
 const p=await browser.newPage({viewport:{width:1440,height:1020}})
 const errors=[]
 p.on('pageerror',err=>errors.push(err.message))
 p.setDefaultTimeout(10000)
 await p.goto('http://127.0.0.1:8713')
 await p.locator('.chart').waitFor()
 await p.getByLabel('Run',{exact:true}).selectOption('phases01')
 await p.getByText('106.34',{exact:false}).first().waitFor()
 await p.screenshot({path:dir+'/overview.png',fullPage:true})
 await p.getByRole('button',{name:'Compare',exact:true}).click()
 await p.locator('tbody').waitFor()
 await p.screenshot({path:dir+'/comparison.png',fullPage:true})
 await p.locator('tbody button').filter({hasText:'host02'}).click()
 await p.locator('.chart').waitFor()
 await p.getByRole('button',{name:'Events',exact:true}).click()
 await p.getByPlaceholder('Filter console text').fill('PERF span=')
 await p.getByText('PERF span=retype phase=begin bits=12',{exact:false}).first().waitFor()
 await p.screenshot({path:dir+'/events.png'})
 await p.getByRole('button',{name:'Overview',exact:true}).click()
 await p.locator('button.gap').first().click()
 await p.locator('.event').first().waitFor()
 await p.getByRole('button',{name:'Overview',exact:true}).click()
 await p.setViewportSize({width:390,height:844})
 await p.locator('.chart').waitFor()
 await p.screenshot({path:dir+'/mobile.png',fullPage:true})
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
 assert.deepEqual(errors,[])
 console.log('PASS run selection, overview, comparison, event filter, gap jump, mobile width')
}finally{await browser.close()}

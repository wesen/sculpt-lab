// Host screenshot of guest JSON. Use Chrome's native JSON formatting control.
import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
const {chromium}=createRequire(resolve('repos/gems/experiments/workspace/package.json'))('playwright-core')
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try{
  const page=await browser.newPage({viewport:{width:420,height:400},deviceScaleFactor:2})
  const url='http://127.0.0.1:8082/samples'
  const response=await page.goto(url)
  assert.equal(response.status(),200)
  const body=await response.json()
  assert.equal(body.samples.length,3)
  await page.keyboard.press('Tab')
  await page.keyboard.press('Space')
  const formatted=await page.locator('pre').innerText()
  assert.ok(formatted.includes('\n'))
  assert.deepEqual(JSON.parse(formatted),body)
  console.log(url,formatted)
  const path=fileURLToPath(new URL('../sources/genode-040-samples.png',import.meta.url))
  await page.screenshot({path,fullPage:true})
}finally{
  await browser.close()
}

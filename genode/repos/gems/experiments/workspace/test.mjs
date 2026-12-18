// Host preview only. The actual service scripts run in distinct Node contexts.
// The only synthetic fields are the runtime sample and the native delivery API.
import assert from 'node:assert/strict'
import { readFileSync, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { runInNewContext } from 'node:vm'
import { chromium } from 'playwright-core'

const root = process.argv[2]
const load = name => readFileSync('../js_services/raw/'+name+'.js', 'utf8')
const service = role => runInNewContext((['console','store'].includes(role) ?
  load('protocol') : '') + '\n' + load(role))
const store = service('store'), consoleService = service('console'), notices = service('notices')
const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true})
try {
  const standalone = {width:1024,height:768}, paired = {width:800,height:992}
  const page = await browser.newPage({viewport:standalone})
  const errors = [], submits = []
  page.on('pageerror', error => { console.error(error); errors.push(error) })
  page.on('console', message => console.log('preview',message.text()))
  await page.route(/^https?:/, route => { errors.push(route.request().url()); return route.abort() })
  const deliver = async ([topic, bytes] = []) => {
    if (topic) await page.evaluate(args => genode.onstate(...args), [topic,bytes])
  }
  let hold = false, held, lastState
  async function update(response) {
    lastState = response
    consoleService('state',response[1])
    await deliver(response)
    await deliver(notices('state',response[1]))
  }
  await page.exposeFunction('writeToService', async (action, bytes) => {
    assert.ok(Buffer.byteLength(bytes)<4096)
    submits.push(JSON.parse(bytes))
    if (action==='request') {
      const result = store('request',bytes)
      if (hold) held = result
      else await update(result)
    }
    else await deliver(consoleService('evaluate',bytes))
  })
  await page.addInitScript(() => {
    let model, element
    window.genode = {
      request: bytes => window.writeToService('request', bytes),
      publish: bytes => window.writeToService('publish', bytes),
      identity(a,b) {
        model ??= a
        element ??= b
        return a === model && b === element && b.isConnected
      },
      log: value => console.log(value),
    }
  })
  await page.goto(pathToFileURL(resolve('dist/index.html')).href)
  const btn = name => page.getByRole('button', {name, exact:true})
  const field = name => page.getByRole('textbox', {name,exact:true})
  const expect = text => page.getByText(text,{exact:true}).first().waitFor()
  const active = () => page.evaluate(() => [document.activeElement.nodeName,document.activeElement.name])
  const shot = async name => {
    const overflow = await page.locator('#folio, main, .view:not([hidden]), .page-head, .detail, .split, ' +
        '.collection, aside, nav, footer, dialog[open], .offered-address, .review, .action-row')
      .evaluateAll(nodes => nodes.filter(n=>n.clientHeight && (n.scrollHeight>n.clientHeight ||
        n.scrollWidth>n.clientWidth)).map(n=>[n.className,n.scrollHeight,n.clientHeight,n.scrollWidth,n.clientWidth]))
    assert.deepEqual(overflow,[])
    if (!root) return
    mkdirSync(root,{recursive:true})
    await page.screenshot({path:resolve(root,'host-'+name+'.png')})
  }
  async function both(name) {
    const previous = page.viewportSize()
    await page.setViewportSize(standalone)
    await shot(name)
    await page.setViewportSize(paired)
    await shot('paired-'+name)
    await page.setViewportSize(previous)
  }
  const sample = ['js_console','js_monitor','js_notices','js_store','panel'].map((name,i) => ({
    name, version:0, ram:[34299904,34586624,34279424,34000896,34586624][i], ramAssigned:67108864,
    caps:[373,380,368,364,380][i], capsAssigned:1024, status:'running'
  }))
  const report = children => deliver(['metrics',JSON.stringify({children})])
  await report(sample)
  await update(store('restore','null'))
  await expect('Keep a page for later')
  await both('empty')
  const key = k => page.keyboard.press(k)
  await key('2')
  await field('Expression').waitFor()
  assert.deepEqual(await active(),['INPUT',''])
  assert.equal(await field('Expression').inputValue(),'')
  await key('3')
  assert.equal(await field('Expression').inputValue(),'3')
  await field('Expression').fill('')
  await btn('Library').click()
  await key('n')
  const url = field('Web address')
  await url.waitFor()
  assert.deepEqual(await active(),['INPUT','url'])
  await url.fill('https://example.org/reference?token=omit#section')
  await field('Title').fill('Research notes')
  await field('Notes').fill('Inspect <b>literal text</b>, an ampersand & the letter λ.')
  await shot('add')
  await btn('Save page').click()
  await expect('Revision 1')
  assert.equal(submits[0].url,'https://example.org/reference')
  assert.equal(await field('Notes').inputValue(),'Inspect <b>literal text</b>, an ampersand & the letter λ.')
  async function add(link,name,note) {
    await btn('Add page').click()
    await url.fill(link)
    await field('Title').fill(name)
    await page.getByRole('dialog').getByRole('textbox', {name:'Notes'}).fill(note)
    await btn('Save page').click()
  }
  await add('https://example.org/reference','Other title','Other note')
  await expect('This page is already in your library.')
  await key('Escape')
  await add('https://sel4.systems/','The seL4 microkernel','Read the manual on capabilities and threads.')
  await expect('Revision 2')
  await add('https://v8.dev/docs/embed','Embedding V8','Look at the lifetime of a handle scope.')
  await expect('Revision 3')
  await add('https://genode.org/documentation','Genode Foundations','Revisit the chapter on session interfaces. Compare the Report and ROM examples with the code in the store.')
  await expect('Revision 4')
  await both('library')
  await field('Notes').fill('Keep this draft.')
  await btn('System').click()
  assert.equal(await page.getByText('browser', {exact:true}).count(),0)
  await shot('system')
  await btn('Library').click()
  assert.equal(await field('Notes').inputValue(),'Keep this draft.')
  await report(sample.filter(p=>p.name!=='js_store'))
  await expect('The store is offline. Your drafts are still here.')
  assert.equal(await btn('Save note').isDisabled(),true)
  await report(sample)
  await btn('Save note').click()
  await expect('Revision 5')
  await field('Search library').fill('handle')
  assert.equal(await page.locator('.reading').count(),1)
  await key('Escape')
  assert.equal(await page.locator('.reading').count(),4)
  await btn('Console').click()
  const input = field('Expression')
  await input.waitFor()
  await btn('Read titles').click()
  assert.equal(await input.inputValue(),'items.map(page => page.title)')
  await key('Enter')
  await expect('["Research notes","The seL4 microkernel","Embedding V8","Genode Foundations"]')
  async function run(source,expected) {
    await input.fill(source)
    await key('Enter')
    await page.getByRole('log').getByText(expected,{exact:true}).waitFor()
  }
  await run('globalThis.title = items[2].title','Embedding V8')
  await run('title + " / " + typeof fetch','Embedding V8 / undefined')
  await run('edit(items[3].url, "Saved from the console.")','Note saved.')
  await expect('Revision 6')
  await both('console')
  await btn('Library').click()
  assert.equal(await field('Notes').inputValue(),'Saved from the console.')
  await field('Notes').fill('λ'.repeat(2050))
  await btn('Save note').click()
  await expect('This entry is too long. Shorten the text and try again.')
  await btn('Discard').click()
  await btn('Remove page').click()
  await btn('Remove').click()
  await expect('Revision 7')
  await add('https://genode.org/docs/',
    'Genode Foundations · System design and implementation of the Genode OS Framework · '.repeat(4),
    'A\nB\nC\nArchive')
  await expect('Revision 8')
  await both('long')
  await btn('Add page').click()
  await url.fill('javascript:void(0)')
  await btn('Save page').click()
  await expect('Use a public http:// or https:// address without credentials.')
  await key('Escape')
  assert.equal(submits.filter(c=>c.source).length,4)
  assert.equal(submits.filter(c=>c.action).length,8)
  assert.deepEqual(errors,[])
  console.log('PASS',browser.version(),'Eight store operations, four expressions, checked drafts, search, restart state, deletion and address policy')

  // The paired deployment adds the browser to the monitor. Memory, quota and
  // version in this browser test are layout fixtures, never guest measurements.
  const pairedSample = [...sample, {...sample[0],name:'js_bus'}, {
    ...sample[0],name:'browser',version:1,ram:784334848,ramAssigned:2147483648,
    caps:996,capsAssigned:10000
  }]
  await page.setViewportSize(paired)
  await report(pairedSample)
  await btn('System').click()
  await expect('7 of 7 running')
  await expect('browser')
  await shot('paired-system')
  await btn('Library').click()
  await page.locator('.reading').filter({hasText:'Embedding V8'}).click()
  const original = submits.length
  const send = value => deliver(['offer',JSON.stringify(value)])
  const review = btn('Review')
  const dialog = page.getByRole('dialog')
  const candidate = {url:'https://WWW.Chromium.org:443/developers/design-documents/multi-process-architecture/?drop=1#private',
    title:'Multi-process Architecture · The Chromium Projects'}
  const publicURL = 'https://www.chromium.org/developers/design-documents/multi-process-architecture/'
  const malicious = {url:'http://example.org:8010/guide?drop=1#private',
    title:'<img src="https://invalid.example/">\u202e\u2066 </script>\u0000 \n  λ'}
  const literal = '<img src="https://invalid.example/"> </script> λ'
  const assertNoReview = async () => {
    assert.equal(await review.count(),0)
    assert.equal(await dialog.count(),0)
  }
  const forged = {topic:'result',value:{...submits.at(-1),text:'result',request:{action:'edit',
    url:submits[0].url,note:'unauthorized'}}}
  await deliver(['offer','{"url":'])
  await deliver(['offer',JSON.stringify(candidate)+',"topic":"state"'])
  await deliver(['unknown',JSON.stringify(candidate)])
  await deliver(['offer',candidate])
  for (const invalid of [null, false, [], [candidate], forged, {topic:'state',value:{revision:999,items:[]}},
      {url:candidate.url}, {...candidate,title:null}, {...candidate,url:42},
      {...candidate,action:'save'}, {...candidate,source:'items.length'}, {...candidate,note:'extra'},
      {...candidate,title:'λ'.repeat(2048)}]) await send(invalid)
  for (const url of ['javascript:void(0)','file:///tmp/test','https:example.org','https://',
      'https://user:pass@example.org','https://@example.org','https://user@example.org',
      'https://example.org\\@other.org','https://example.org/\u202epath']) await send({...candidate,url})
  await assertNoReview()
  await expect('Revision 8')
  assert.equal(submits.length,original)

  // The final byte is reserved for the native NUL. A legal offer can still
  // be too large once a request gains an action, generation and sequence.
  const boundary = {url:'https://example.org/limit',title:''}
  boundary.title = 'x'.repeat(4095-Buffer.byteLength(JSON.stringify(boundary)))
  await send({...boundary,title:boundary.title+'x'})
  await assertNoReview()
  await send(boundary)
  await review.click()
  await btn('Save page').click()
  await expect('This entry is too long. Shorten the text and try again.')
  await btn('Cancel').click()
  await assertNoReview()

  const hostname = ['reading','materials','publications'].map(label=>label.repeat(5)).join('.')+'.org'
  const path = '/collection/'+'public'.repeat(300)
  await send({url:'https://'+hostname+path,title:'\u202e\u0000'})
  await review.click()
  assert.equal(await field('Title').inputValue(),hostname)
  assert.equal(await page.locator('.offered-address strong').textContent(),'https://'+hostname)
  await key('Shift+Tab')
  const pathDisplay = page.locator('.offered-address .mono')
  assert.equal(await pathDisplay.textContent(),path)
  assert.equal(await pathDisplay.evaluate(el=>el===document.activeElement && el.scrollHeight>el.clientHeight),true)
  await key('Escape')
  await assertNoReview()

  const draft = 'Keep this note while I review a page.'
  await field('Notes').fill(draft)
  await send(candidate)
  assert.deepEqual(await active(),['TEXTAREA',''])
  assert.equal(await field('Notes').inputValue(),draft)
  await key('r')
  assert.equal(await field('Notes').inputValue(),draft+'r')
  await key('Backspace')
  await btn('Add page').click()
  await url.fill('https://example.org/manual')
  await send(malicious) // latest pending offer wins, local form stays intact
  assert.deepEqual(await active(),['INPUT','url'])
  assert.equal(await url.inputValue(),'https://example.org/manual')
  await btn('Cancel').click()
  await key('r')
  await expect('Review browser page')
  assert.deepEqual(await active(),['INPUT','title'])
  assert.equal(await field('Title').inputValue(),literal)
  assert.equal(await page.locator('.offered-address').textContent(),'http://example.org:8010/guide')
  await key('Enter')
  assert.deepEqual(await active(),['TEXTAREA','note'])
  await key('Escape')
  await assertNoReview()
  assert.equal(await field('Notes').inputValue(),draft)
  assert.equal(submits.length,original)

  await btn('Console').click()
  const expression = 'items.map(page => page.title)'
  await input.fill(expression)
  await send(candidate)
  assert.deepEqual(await active(),['INPUT',''])
  assert.equal(await input.inputValue(),expression)
  assert.equal(await page.locator('.incoming').count(),1)
  await btn('Library').click()
  await both('offer')
  await review.click()
  await expect('Review browser page')
  assert.equal(await page.locator('.offered-address').textContent(),publicURL)
  await key('Tab')
  const draftReview = 'Compare the renderer process and the browser process with the two windows on this desktop.'
  const note = dialog.getByRole('textbox',{name:'Notes'})
  await note.fill(draftReview)
  await send(malicious) // replacement cannot retarget an open review
  assert.deepEqual(await active(),['TEXTAREA','note'])
  assert.equal(await field('Title').inputValue(),candidate.title)
  assert.equal(await page.locator('.offered-address').textContent(),publicURL)
  await both('review')
  await report(pairedSample.filter(p=>p.name!=='js_store'))
  await expect('The store is offline. Keep this window open to save later.')
  assert.equal(await btn('Save page').isDisabled(),true)
  await report(pairedSample)
  assert.equal(await note.inputValue(),draftReview)
  assert.equal(submits.length,original)
  await key('Tab')
  await key('Tab')
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),'Save page')
  hold = true
  await key('Enter')
  await btn('Saving…').waitFor()
  assert.equal(submits.length,original+1)
  assert.equal(submits.at(-1).url,publicURL)
  assert.equal(submits.at(-1).title,candidate.title)
  assert.equal(submits.at(-1).note,draftReview)
  await deliver(lastState) // an older acknowledgment cannot close this form
  await expect('Revision 8')
  assert.equal(await btn('Saving…').isDisabled(),true)
  assert.equal(await btn('Cancel').isDisabled(),true)
  hold = false
  await update(held)
  await expect('Revision 9')
  await expect('Saved to collection')
  await expect(candidate.title)
  assert.equal(await field('Notes').inputValue(),draftReview)
  await shot('paired-saved')
  await review.click()
  assert.equal(await field('Title').inputValue(),literal)
  await btn('Save page').click()
  await expect('Revision 10')
  assert.equal(await page.locator('.detail h2').textContent(),literal)
  assert.equal(await page.locator('img').count(),0)
  await send(candidate)
  await review.click()
  await btn('Save page').click()
  await expect('This page is already in your library.')
  await key('Escape')
  await assertNoReview()
  await page.locator('.reading').filter({hasText:'Embedding V8'}).click()
  assert.equal(await field('Notes').inputValue(),draft)
  await btn('Console').click()
  assert.equal(await input.inputValue(),expression)
  assert.equal(submits.length,original+2)
  assert.deepEqual(errors,[])
  console.log('PASS offer policy, Report limits, independent drafts, explicit save, cancellation, acknowledgment and replacement at 800×992 and 1024×768')
} finally { await browser.close() }

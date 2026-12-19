// Diagnostic ROM only. Replace the source literal with a JSON string containing
// scripts/observatory.html before inlining. Only fixed, synthetic input is used.
;(() => {
  const source = __OBSERVATORY_SOURCE__
  const mark = text => genode.log('G046 ' + text)
  async function run() {
    while (!window.__relay?.ready) await new Promise(resolve => setTimeout(resolve,100))
    mark('start')
    let stage
    async function check(name,body) {
      stage = 'begin'
      const begin = performance.now()
      try {
        const detail = await body()
        mark(name + ' ok ' + detail + ' ms=' + Math.round(performance.now()-begin))
      } catch (e) {
        mark(name + ' fail stage=' + stage + ' ' + e.name + ' ms=' + Math.round(performance.now()-begin))
      }
    }
    await check('task',async ()=>{
      const markdown = '🧭'.repeat(4097)
      const snapshot = {docs:[{id:'meter',title:'Solar',markdown}]}
      const result = await runInWorker('console.log("ready"); return [typeof host,typeof fetch,typeof genode,6*7,env.docs.get("meter").markdown]',snapshot)
      if (!result.ok || result.logs[0] !== 'ready' || result.value.slice(0,4).join('/') !== 'undefined/undefined/undefined/42' || result.value[4] !== markdown)
        throw Error()
      return 'private=true answer=42 units=' + markdown.length
    })
    await check('syntax',async ()=>{
      const result = await runInWorker('return (',{})
      if (result.ok || !result.error.includes('SyntaxError')) throw Error()
      return 'rejected=true'
    })
    mark('watchdog start')
    await check('watchdog',async ()=>{
      const result = await runInWorker('return new Promise(()=>{})',{})
      if (result.ok || !result.error.includes('timed out after 10 s')) throw Error()
      return 'timedOut=true'
    })
    async function exportFile(filename,data,verify) {
      stage = 'save'
      const {revision} = await relayDownloads.save({filename,data})
      stage = 'read'
      const text = await relayStore.files.read('exports/' + filename,revision)
      stage = 'compare'
      if (!verify(text)) throw Error()
      return 'revision=' + revision + ' units=' + text.length
    }
    await check('markdown',()=>exportFile('observatory.md','# Observatory',s => s === '# Observatory'))
    await check('pdf',async ()=>{
      stage = 'jsPDF'
      const pdf = await mdToPdf('Observatory','# Solar generation')
      return exportFile('observatory.pdf',pdf,s => atob(s.split(',')[1]).startsWith('%PDF-'))
    })
    await check('png',async ()=>{
      stage = 'canvas'
      const [canvas_,context] = canvas(96,48)
      context.fillStyle = '#78a098'
      context.fillRect(0,0,96,48)
      stage = 'pixels'
      const src = cvOut(canvas_,'png').src
      if (!src.startsWith('data:image/png;base64,')) throw Error()
      return exportFile('observatory.png',dataUrlBytes(src),s => s === src)
    })
    await check('artifact',async ()=>{
      const c = mkChat('Station 04')
      const m = {id:uid('m'),n:0,role:'agent',branches:[[]],bi:0,status:'done',created:Date.now()}
      c.msgs.push(m)
      const active = new Run(c,m)
      const ctx = {callId:'station',signal:active.ctl.signal}
      await TOOLS.create_artifact(active,{code:source,title:'Observatory'},ctx)
      const id = active.parts[0].aid
      const code = source.replace('06:00','09:00')
      await TOOLS.update_artifact(active,{id,code,note:'Start at 09:00'},ctx)
      await ST.saveChat(c)
      await ST.saveMsg(c,m)
      if (!(await TOOLS.read_artifact(active,{id,version:1})).output.includes('06:00') ||
          !(await TOOLS.read_artifact(active,{id,version:2})).output.includes('09:00')) throw Error()
      openTab('artifact',id)
      return 'versions=2'
    })
    await check('preview',async ()=>{
      const child = await relayCompute.preview(source.replace('06:00','09:00'))
      return 'epoch=' + child.epoch
    })
    mark('done')
  }
  let result
  window.test46 = () => result ||= run()
  if (!window.__manual46) window.test46()
})()

// Classic script loaded after tools.js, views.js and export.js. Keep Relay's
// original tools, version store, workspace snapshot and export formatters.
;(() => {
  'use strict'
  // Native sessions multiplex messages through Report. Relay's browser policy
  // expects HTTP/1 when navigation.nextHopProtocol is empty. Keep the number
  // of top-level runs and use the existing two-child budget in host/sessions.
  const browserBudget = connectionBudget
  connectionBudget = () => ({...browserBudget(),proto:'Report',kids:2})
  const artifactTool = RelayCore.TOOL_SPECS.find(t => t.name === 'create_artifact')
  artifactTool.description = 'Create a small app as a complete, self-contained HTML document with inline CSS and JavaScript. The person selects Open in Atlas to run it in a separate 800 by 768 window without network access. Returns the artifact ID for update_artifact.'
  RelayCore.SYSTEM += '\nOn Sculpt every artifact must be self-contained. Its preview opens in a separate Atlas window when the person selects Open in Atlas. Use inline scripts, styles and local data only.'

  const call = payload => window.relayCall('compute',payload)
  function check(signal) {
    if (signal?.aborted) throw Error('stopped')
  }

  async function submit(kind,input,signal) {
    check(signal)
    const {job,size} = await call({op:'begin',kind,length:input.length})
    const send = (op,fields) => call({kind,job,op,...fields})
    try {
      for (let offset = 0; offset < input.length;) {
        check(signal)
        let text = input.slice(offset,offset + size)
        if (offset + text.length < input.length && /[\uD800-\uDBFF]$/.test(text)) text = text.slice(0,-1)
        await send('append',{offset,text})
        offset += text.length
      }
      check(signal)
      const child = await send('start')
      if (kind === 'preview') return child
      let output = ''
      for (;;) {
        check(signal)
        const part = await send('poll',{offset:output.length})
        if (part.pending) {
          // At most 100 idle polls during Relay's ten-second worker timeout.
          await new Promise(resolve => setTimeout(resolve,100))
          continue
        }
        output += part.text
        if (part.done) return JSON.parse(output)
      }
    } catch (e) {
      await send('cancel').catch(() => {})
      throw e
    }
  }

  // Parallel chat sessions share one reserved task slot. An aborted job is
  // checked before its first upload and before each additional request.
  let queue = Promise.resolve()
  runInWorker = (code,env,signal) => {
    const task = queue.then(() => submit('task',JSON.stringify({code,env,prelude:WORKER_PRELUDE}),signal))
      .catch(e => ({ok:false,error:e.message,logs:[]}))
    queue = task.then(() => {})
    return task
  }

  function preview(code) {
    return submit('preview',checkHtml(code))
  }
  function stop() {
    return call({op:'stop',kind:'preview'})
  }
  window.relayCompute = {preview,stop}

  // Never mount generated markup in the workbench, including when an artifact
  // first arrives from a tool. The selected version runs on an explicit click.
  artFrame = (artifact,code) => {
    const status = h('span',{class:'dim',role:'status'},'Opening a version replaces the current preview.')
    const start = h('button',{class:'btn pri'},'Open in Atlas')
    const close = h('button',{class:'btn'},'Stop preview')
    async function change(open) {
      start.disabled = close.disabled = true
      status.textContent = open ? 'Starting…' : 'Stopping…'
      try {
        const child = open ? await preview(code) : await stop()
        status.textContent = open ? 'Preview requested · launch ' + child.epoch : 'Preview stopped.'
      } catch (e) {
        status.textContent = e.message
      } finally {
        start.disabled = close.disabled = false
      }
    }
    start.onclick = () => change(true)
    close.onclick = () => change(false)
    return h('section',{style:{margin:'auto',padding:'20px',maxWidth:'400px',display:'grid',gap:'12px'}},
      h('div',{style:{color:'var(--ui)',letterSpacing:'.1em',fontSize:'10px'}},'ATLAS  /  PREVIEW'),
      h('strong',{style:{fontSize:'18px',overflowWrap:'anywhere'}},artifact.title),
      h('div',{class:'dim'},'Runs in a separate window without access to Relay files, chats or the network.'),
      h('div',{style:{display:'flex',gap:'6px',flexWrap:'wrap'}},start,close),status)
  }

  // The static reader used for HTML downloads ships with the local document.
  viewerSrc = Promise.resolve(JSON.parse(document.getElementById('relay-viewer').textContent))

  function fileText(filename,data) {
    if (typeof data === 'string') return data
    const mime = {pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp'}
    const type = mime[filename.split('.').pop().toLowerCase()] || 'application/octet-stream'
    // Relay exports PDFs as ArrayBuffer and raster images as Uint8Array.
    // Blink's Blob path needs POSIX shared memory. Encode the existing bytes
    // directly. Full groups of three never add padding inside the result.
    const bytes = data instanceof Uint8Array ? data : new Uint8Array(data)
    const block = 3 * 4096 // 12 KiB, below agent.js's 16 KiB spread limit
    const parts = ['data:' + type + ';base64,']
    for (let i = 0; i < bytes.length; i += block)
      parts.push(btoa(String.fromCharCode(...bytes.subarray(i,i + block))))
    return parts.join('')
  }
  window.relayDownloads = {
    async save({filename,data}) {
      try {
        if (typeof filename !== 'string' || !filename || filename === '.' || filename === '..' ||
            /[\/\\\0]/.test(filename) || new TextEncoder().encode(filename).length > 200)
          throw Error('Use a single file name of up to 200 bytes')
        const text = fileText(filename,data)
        const revision = await window.relayStore.files.write('exports/' + filename,text)
        return {status:'saved',revision}
      } catch (e) {
        // Slop's saveFile displays this error without attempting an external save.
        throw Object.assign(Error(e.message),{code:'bad_request'})
      }
    }
  }
})()

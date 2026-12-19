/* Relay's agent capability over Sculpt's bounded Report transport.
 * One request at a time on the wire. Independent runs can wait for each other. */
(() => {
  'use strict'
  const frame = 24 * 1024, block = 16 * 1024
  const encoder = new TextEncoder()
  const imageTag = Symbol('page tool images')
  const fail = (code, message) => Object.assign(new Error(message), {code})
  const cancelled = () => fail('cancelled', 'The answer was stopped')
  const base64 = bytes => btoa(String.fromCharCode(...bytes))

  async function exchange(request) {
    const physical = async payload => {
      const reply = await window.relayCall('agent', payload)
      if (!reply) throw fail('upstream_error', 'Missing agent reply')
      if (reply.error) throw fail(reply.code, reply.error)
      return reply
    }
    const bytes = encoder.encode(JSON.stringify(request))
    let reply
    if (bytes.length <= frame) reply = await physical(request)
    else {
      for (let i = 0; i < bytes.length; i += block) {
        reply = await physical({op: 'fragment', data: base64(bytes.subarray(i, i + block)), final: i + block >= bytes.length})
      }
    }
    if (!reply.chunk) return reply
    const decoder = new TextDecoder('utf-8', {fatal: true})
    let json = ''
    for (;;) {
      const part = Uint8Array.from(atob(reply.chunk), ch => ch.charCodeAt(0))
      json += decoder.decode(part, {stream: reply.more})
      if (!reply.more) return JSON.parse(json)
      reply = await physical({op: 'next'})
    }
  }

  let tail = Promise.resolve()
  function call(request) {
    const reply = tail.then(() => exchange(request))
    tail = reply.catch(() => {})
    return reply
  }

  // Relay's packaged blobOf returns the stored data URL. The native Blink
  // build can draw this image without constructing a shared-memory Blob.
  // Keep Slop web/runtime/src/images.ts's dimension and JPEG policy.
  async function pictures(images) {
    if (!images) return []
    const sources = typeof images === 'string' ? [images] : images
    if (sources.length > 4) throw fail('image_rejected', 'At most four images')
    const list = []
    let total = 0
    for (const src of sources) {
      if (!/^data:image\/(jpeg|png|webp|gif);base64,/i.test(src)) throw fail('image_rejected', 'Expected JPEG, PNG, WebP or GIF')
      const image = await loadImg(src)
      const scale = Math.min(1, 1568 / Math.max(image.width, image.height))
      const [cv, ctx] = canvas(image.width * scale, image.height * scale)
      ctx.fillStyle = '#fff'
      ctx.fillRect(0, 0, cv.width, cv.height)
      ctx.drawImage(image, 0, 0, cv.width, cv.height)
      const data = cv.toDataURL('image/jpeg', 0.85).split(',')[1]
      total += atob(data).length
      if (total > 8 * 1024 * 1024) throw fail('image_rejected', 'Images exceed 8 MiB')
      list.push({mimeType: 'image/jpeg', data})
    }
    return list
  }

  async function execute(tools, {toolName, toolCallId, input}, signal) {
    const tool = tools.get(toolName)
    if (!tool) return {error: 'Undeclared page tool'}
    try {
      const result = await tool.execute(input, {callId: toolCallId, signal})
      if (!result?.[imageTag]) return {value: result}
      return {value: result.value, images: await pictures(result.images)}
    } catch (e) {
      return {error: e.message || 'The page tool failed'}
    }
  }

  async function open(key, options = {}) {
    const tools = new Map((options.tools || []).map(t => [t.name, t]))
    const schemas = [...tools.values()].map(({name, description, inputSchema}) => ({name, description, inputSchema}))
    const {id, fresh} = await call({op: 'open', key, options: {...options, tools: schemas}})
    const listeners = new Set()
    let active, closed = false
    async function send(text, {context, images, signal, onText} = {}) {
      if (closed || signal?.aborted) throw cancelled()
      if (active) throw fail('run_active', 'Another answer is running')
      const ctl = active = new AbortController()
      const abort = () => ctl.abort()
      signal?.addEventListener('abort', abort, {once: true})
      let run, terminal, answer = ''
      const cancel = () => { if (run) call({op: 'cancel', id, run}).catch(() => {}) }
      try {
        const prepared = await pictures(images)
        if (ctl.signal.aborted) throw cancelled()
        run = (await call({op: 'send', id, text, context, images: prepared})).run
        if (ctl.signal.aborted) { cancel(); throw cancelled() }
        ctl.signal.addEventListener('abort', cancel, {once: true})
        for (;;) {
          const {events, done} = await call({op: 'poll', id, run})
          for (const event of events) {
            const {name, payload} = event
            for (const fn of listeners) fn(event)
            if (name === 'ChatTextPatch') {
              answer += payload.text
              onText?.({text: answer, delta: payload.text})
            }
            if (name === 'ChatFrontendToolCallRequested' && !ctl.signal.aborted) {
              // The original tool may open another session. No transport
              // request is held while the guest decides or runs the tool.
              const result = await execute(tools, payload, ctl.signal)
              if (!ctl.signal.aborted) await call({op: 'result', id, run, callId: payload.toolCallId, ...result})
            }
            if (/^ChatRun(Finished|Stopped|Failed)$/.test(name)) terminal = event
          }
          if (done) {
            if (terminal?.name === 'ChatRunStopped') throw cancelled()
            if (terminal?.name === 'ChatRunFailed') throw fail(terminal.payload.code, terminal.payload.error)
            if (terminal?.name !== 'ChatRunFinished') throw fail('upstream_error', 'Missing end of answer')
            return {text: answer, truncated: terminal.payload.truncated}
          }
          // Cap idle polling at 20 requests/s (three 60 Hz display intervals).
          if (!events.length) await new Promise(resolve => setTimeout(resolve, 50))
        }
      } finally {
        if (!terminal && run && !ctl.signal.aborted) cancel()
        signal?.removeEventListener('abort', abort)
        ctl.signal.removeEventListener('abort', cancel)
        active = null
      }
    }
    return {
      id, key, fresh, send,
      on(fn) { listeners.add(fn); return () => listeners.delete(fn) },
      close() { closed = true; active?.abort(); listeners.clear() },
    }
  }

  window.relayAgent = Object.freeze({
    limits: () => call({op: 'limits'}), open,
    imageResult: (value, images) => ({[imageTag]: true, value, images}),
  })
})()

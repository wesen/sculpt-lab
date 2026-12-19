import { randomUUID } from 'node:crypto'

// Match apps/relay/js/agent.js and Slop's pkg/doors/pages/agent/agent.go.
// One 8 MiB image set encoded in base64, plus maximally escaped input,
// fits within 16 MiB. Keep room for one prior image-bearing exchange.
const KiB = 1024
export const maxRequest = 16 * 1024 * KiB
const maxHistory = 2 * maxRequest
const maxSessions = 6 * (1 + 2) + 2 // HTTP/2 budget: six runs, two children each, two idle
const maxToolWait = 30 * 60_000

const publicCode = Symbol('safe diagnostics')

function check(value, message, code = 'invalid_request') {
  if (!value) throw Object.assign(new Error(message), { [publicCode]: code })
}

export function failure(error) {
  // Never return raw SDK exceptions or a provider's response to the page.
  return error?.[publicCode]
    ? { code: error[publicCode], error: error.message }
    : { code: 'upstream_error', error: 'The model call failed' }
}

function bounded(n, limit) {
  check(Number.isSafeInteger(n) && n > 0 && n <= limit, 'Invalid model limit')
  return n
}

function settings(models, options) {
  const { model, modelTier = 'default', system = '', tools = [] } = options
  const [id, level] = model ? model.split(':') : []
  const pick = models.find(({ info }) => model
    ? info.provider + '/' + info.id === id
    : info.tier === modelTier)
  check(pick, 'The requested model is unavailable', 'model_unavailable')
  const reasoning = level || options.effort || pick.effort
  check(!reasoning || pick.info.thinkingLevels.includes(reasoning), 'Unsupported thinking level')
  check(typeof system === 'string' && Buffer.byteLength(system) <= 256 * KiB, 'System message is too large')
  check(Array.isArray(tools), 'Expected tool descriptions')
  const schemas = tools.map(({ name, description = '', inputSchema = { type: 'object' } }) => {
    check(typeof name === 'string' && /^[-A-Za-z0-9_]{1,128}$/.test(name) &&
      typeof description === 'string' && inputSchema?.type === 'object', 'Invalid tool declaration')
    return { name, description, parameters: inputSchema }
  })
  return {
    pick, reasoning, systemPrompt: system, tools: schemas,
    maxRounds: bounded(options.maxRounds ?? 30, 60),
    maxTokens: bounded(options.maxTokens ?? 16384, 65536),
    toolTimeout: bounded(options.toolTimeout ?? 10 * 60_000, maxToolWait),
  }
}

function pictures(images = [], model) {
  check(Array.isArray(images) && images.length <= 4, 'At most four images', 'image_rejected')
  check(!images.length || model.images, 'The selected model cannot read images', 'images_unavailable')
  let bytes = 0
  return images.map(({ data, mimeType }) => {
    check(mimeType === 'image/jpeg' && typeof data === 'string' && data &&
      Buffer.from(data, 'base64').toString('base64') === data, 'Invalid prepared image', 'image_rejected')
    bytes += Buffer.byteLength(data, 'base64')
    check(bytes <= 8 * 1024 * KiB, 'Images exceed 8 MiB', 'image_rejected')
    return { type: 'image', data, mimeType }
  })
}

class Run {
  id = randomUUID()
  ctl = new AbortController()
  events = []
  bytes = 0
  done = false
  pending = null

  constructor(session, { text, images, context = '' }) {
    check(typeof text === 'string' && text.trim(), 'The message is empty')
    check(Buffer.byteLength(text) <= 256 * KiB && typeof context === 'string' &&
      Buffer.byteLength(context) <= 64 * KiB, 'Message or context is too large', 'prompt_too_large')
    this.settings = session.settings
    const content = [{ type: 'text', text }, ...pictures(images, this.settings.pick.info)]
    if (context) content.push({ type: 'text', text: context })
    this.messages = [...session.history, { role: 'user', content, timestamp: Date.now() }]
    this.messageId = 'chat-msg-' + this.id
  }

  emit(name, payload) {
    const event = { name, payload }
    this.bytes += Buffer.byteLength(JSON.stringify(event))
    check(this.bytes <= maxRequest, 'Too many unread agent events')
    this.events.push(event)
  }

  poll() {
    this.bytes = 0
    const events = this.events
    this.events = []
    return { events, done: this.done }
  }

  cancel() {
    this.ctl.abort()
    this.pending?.reject(this.ctl.signal.reason)
  }

  async tool(call) {
    const { id: toolCallId, name: toolName, arguments: input } = call
    const names = { toolCallId, toolName }
    check(this.settings.tools.some(t => t.name === toolName), 'The model requested an undeclared tool')
    this.emit('ChatFrontendToolCallRequested', { ...names, input })
    let timer
    try {
      const result = await new Promise((resolve, reject) => {
        this.pending = { toolCallId, resolve, reject }
        timer = setTimeout(() => reject(new Error('Tool timed out')), this.settings.toolTimeout)
      })
      this.ctl.signal.throwIfAborted()
      const isError = !!result.error
      const value = isError ? result.error : result.value
      const text = typeof value === 'string' ? value : JSON.stringify(value ?? null)
      const content = [{ type: 'text', text }, ...pictures(result.images, this.settings.pick.info)]
      this.messages.push({ role: 'toolResult', ...names, content, isError, timestamp: Date.now() })
      this.emit('ChatFrontendToolResultReceived', { ...names, status: isError ? 'error' : 'success', result: value })
    } finally {
      clearTimeout(timer)
      this.pending = null
    }
  }

  async round(number) {
    const { pick, systemPrompt, tools, reasoning, maxTokens } = this.settings
    const { signal } = this.ctl
    const start = Date.now()
    const stream = pick.stream({ messages: this.messages, systemPrompt, tools }, { signal, reasoning, maxTokens })
    for await (const e of stream) {
      signal.throwIfAborted()
      const [type, action] = e.type.split('_')
      if (type === 'text' || type === 'thinking') {
        const messageId = [this.messageId, type, number, e.contentIndex].join(':')
        const name = type === 'text' ? 'ChatText' : 'ChatReasoning'
        if (action === 'start') this.emit(name + 'SegmentStarted', { messageId })
        if (action === 'delta') this.emit(name + 'Patch', { messageId, text: e.delta })
        if (action === 'end') this.emit(name + 'SegmentFinished', { messageId, content: e.content })
      } else if (type === 'toolcall') {
        const call = e.toolCall ?? e.partial.content[e.contentIndex]
        const names = { toolCallId: call.id, toolName: call.name }
        if (action === 'start') this.emit('ChatToolCallStarted', names)
        if (action === 'delta') this.emit('ChatToolArgumentsPatch', { ...names, arguments: e.delta })
        if (action === 'end') this.emit('ChatToolCallRequested', { ...names, input: call.arguments })
      } else if (type === 'done') {
        const u = e.message.usage ?? {}
        this.emit('ChatProviderCallFinished', {
          usage: { inputTokens: u.input, outputTokens: u.output, cacheReadInputTokens: u.cacheRead },
          durationMs: Date.now() - start,
        })
        return e.message
      } else if (type === 'error') break
    }
    throw new Error('Provider did not complete the round')
  }

  async execute(session) {
    const { pick, maxRounds } = this.settings
    const { signal } = this.ctl
    // Bound a disconnected page's run as well as each individual tool wait.
    const expiry = setTimeout(() => this.cancel(), maxToolWait)
    try {
      this.emit('ChatRunStarted', { messageId: this.messageId, model: pick.info.provider + '/' + pick.info.id })
      for (let n = 0; n < maxRounds; n++) {
        check(Buffer.byteLength(JSON.stringify(this.messages)) <= maxHistory, 'Conversation too large', 'prompt_too_large')
        const message = await this.round(n)
        signal.throwIfAborted()
        this.messages.push(message)
        const calls = message.content.filter(part => part.type === 'toolCall')
        if (!calls.length) {
          this.emit('ChatRunFinished', { truncated: message.stopReason === 'length' })
          session.history = this.messages
          return
        }
        check(n + 1 < maxRounds, 'Model round limit reached', 'max_rounds')
        for (const call of calls) {
          signal.throwIfAborted()
          await this.tool(call)
        }
      }
    } catch (error) {
      const stopped = signal.aborted
      this.cancel()
      this.events.push(stopped
        ? { name: 'ChatRunStopped', payload: {} }
        : { name: 'ChatRunFailed', payload: failure(error) })
    } finally {
      clearTimeout(expiry)
      this.done = true
    }
  }
}

export class Sessions {
  byKey = new Map()
  constructor(models) { this.models = models }

  open({ key, options = {} }) {
    check(typeof key === 'string' && key && key.length <= 200, 'Invalid session key')
    let session = this.byKey.get(key)
    const fresh = !session
    if (!session) {
      const config = settings(this.models, options)
      if (this.byKey.size >= maxSessions) {
        const idle = [...this.byKey.values()].find(s => !s.run || s.run.done)
        check(idle, 'All sessions are active', 'run_active')
        this.byKey.delete(idle.key)
      }
      session = { key, id: randomUUID(), settings: config, history: [] }
    }
    this.byKey.delete(key)
    this.byKey.set(key, session)
    return { id: session.id, fresh }
  }

  dispatch(request) {
    const { op, id } = request
    if (op === 'limits') return { available: !!this.models.length, allowed: !!this.models.length, models: this.models.map(m => m.info) }
    if (op === 'open') return this.open(request)
    const session = [...this.byKey.values()].find(s => s.id === id)
    check(session, 'Reopen the agent session')
    if (op === 'send') {
      check(!session.run || session.run.done, 'Another answer is running', 'run_active')
      const run = session.run = new Run(session, request)
      void run.execute(session)
      return { run: run.id }
    }
    const run = session.run
    check(run && run.id === request.run, 'Unknown agent run')
    if (op === 'poll') return run.poll()
    if (op === 'cancel') run.cancel()
    else if (op === 'result') {
      check(run.pending && run.pending.toolCallId === request.callId, 'Unknown tool request')
      run.pending.resolve(request)
      run.pending = null
    } else check(false, 'Unknown agent operation')
    return { ok: true }
  }

  stop() {
    for (const session of this.byKey.values()) session.run?.cancel()
  }
}

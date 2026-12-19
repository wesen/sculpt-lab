// Explicit offline test provider. It emits the same event types as Pi and
// never loads a model client. Synthetic text and picker labels identify it.
import { randomUUID } from 'node:crypto'

async function* stream({ messages }, { signal }) {
  const last = messages.at(-1)
  const prompt = last.content[0].text
  const match = last.role === 'user' && /^\[tool:([-\w]+)\]\s*(.*)$/s.exec(prompt)
  const message = { role: 'assistant', content: [], timestamp: Date.now(), stopReason: 'stop' }
  const part = { contentIndex: 0, partial: message }
  if (match) {
    const call = { type: 'toolCall', id: randomUUID(), name: match[1], arguments: JSON.parse(match[2] || '{}') }
    message.content.push(call)
    message.stopReason = 'toolUse'
    yield { ...part, type: 'toolcall_start' }
    yield { ...part, type: 'toolcall_delta', delta: JSON.stringify(call.arguments) }
    yield { ...part, type: 'toolcall_end', toolCall: call }
  } else {
    if (prompt === '[wait]') {
      signal.throwIfAborted()
      await new Promise(resolve => signal.addEventListener('abort', resolve, { once: true }))
      signal.throwIfAborted()
    }
    const prefix = 'Fixture ' + messages.filter(m => m.role === 'user').length + ' · '
    const text = prefix + (last.role === 'toolResult' ? last.toolName + ' returned ' : '') + prompt
    message.content.push({ type: 'text', text })
    yield { ...part, type: 'text_start' }
    yield { ...part, type: 'text_delta', delta: prefix }
    yield { ...part, type: 'text_delta', delta: text.slice(prefix.length) }
    yield { ...part, type: 'text_end', content: text }
  }
  yield { type: 'done', message, reason: message.stopReason }
}

export const fixtureModels = ['quick', 'default', 'complex'].map(tier => ({
  info: { id: tier, tier, name: 'Fixture ' + tier, provider: 'fixture', images: true, reasoning: false, thinkingLevels: [] },
  stream,
}))

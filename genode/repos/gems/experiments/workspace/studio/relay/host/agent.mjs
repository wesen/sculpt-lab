#!/usr/bin/env node
// Persistent private operator subprocess. One physical request and reply
// per line. Inference runs independently of this request loop.
import { createInterface } from 'node:readline'
import { parseArgs } from 'node:util'
import { once } from 'node:events'
import { Sessions, failure, maxRequest } from './sessions.mjs'
import { liveModels } from './providers.mjs'
import { fixtureModels } from './fixture.mjs'

const { values } = parseArgs({ options: {
  fixture: { type: 'boolean' }, pi: { type: 'string' },
  allow: { type: 'string', default: 'lunaroute,bling' },
} })
const frame = 24 * 1024
const block = 16 * 1024 // 21,848 Base64 bytes plus framing fits the 24 KiB budget
let sessions = new Sessions(values.fixture ? fixtureModels : [])
let input = [], bytes = 0, output

function next() {
  if (!output) throw new Error()
  const chunk = output.subarray(0, block).toString('base64')
  output = output.length > block ? output.subarray(block) : null
  return JSON.stringify({ chunk, more: !!output })
}

async function receive(line, first) {
  if (Buffer.byteLength(line) > frame) throw new Error()
  let request = JSON.parse(line)
  if (first && request.op === 'authorize' && !values.fixture) {
    const models = await liveModels(values.pi, values.allow.split(','), request.credentials)
    if (!models.length) return JSON.stringify({ code: 'model_unavailable', error: 'No approved model available' })
    sessions = new Sessions(models)
    return JSON.stringify({ ok: true })
  }
  if (request.op === 'next') return next()
  output = null
  if (request.op === 'fragment') {
    const part = Buffer.from(request.data, 'base64')
    bytes += part.length
    if (!part.length || bytes > maxRequest) throw new Error()
    input.push(part)
    if (!request.final) return JSON.stringify({ ok: true })
    request = JSON.parse(Buffer.concat(input, bytes).toString('utf8'))
  }
  input = []
  bytes = 0
  // Only the direct, first physical line above is allowed to authorize.
  if (request.op === 'authorize') return JSON.stringify({ code: 'not_allowed', error: 'Private operation' })
  const json = JSON.stringify(sessions.dispatch(request))
  if (Buffer.byteLength(json) <= frame) return json
  output = Buffer.from(json)
  return next()
}

let first = true
const lines = createInterface({ input: process.stdin, crlfDelay: Infinity })
for await (const line of lines) {
  let reply
  try {
    reply = await receive(line, first)
  } catch (error) {
    input = []
    bytes = 0
    output = null
    reply = JSON.stringify(failure(error))
  }
  first = false
  if (!process.stdout.write(reply + '\n')) await once(process.stdout, 'drain')
}
sessions.stop()

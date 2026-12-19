#!/usr/bin/env node
// Sole owner of the QEMU operator socket while connected. CLI traffic uses
// <socket>.ctl. The guest vault alone initiates requests to the model process.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { chmod } from 'node:fs/promises'
import { createConnection, createServer } from 'node:net'
import { createInterface } from 'node:readline'
import { setTimeout as sleep } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { credentials } from './import.mjs'

const { values } = parseArgs({ options: {
  socket: { type: 'string' }, fixture: { type: 'boolean' }, pi: { type: 'string' },
  allow: { type: 'string', default: 'lunaroute,bling' },
} })
if (!values.socket) throw Error('Usage: node bridge.mjs --socket PATH [--fixture] [--pi PATH] [--allow PROVIDERS]')
const ctl = values.socket + '.ctl'
const capacity = 65536 // Channel::capacity, matching studio/deploy.py
const timeout = 30_000 // same operator deadline as deploy.exchange()
const args = [fileURLToPath(new URL('./agent.mjs', import.meta.url)), '--allow', values.allow]
if (values.fixture) args.push('--fixture')
if (values.pi) args.push('--pi', values.pi)
let agent, operator, pending, server
let queue = Promise.resolve()

function lock() {
  agent?.child.kill()
  agent = undefined
}

function stop(code) {
  lock()
  server?.close()
  operator?.destroy()
  process.exit(code)
}
process.on('SIGINT', () => stop(0))
process.on('SIGTERM', () => stop(0))

async function infer(data) {
  if (data.op === 'lock') {
    lock()
    return {ok:true}
  }
  if (!agent) {
    if (!values.fixture && data.op !== 'authorize') return {error:'Reopen the model vault'}
    const child = spawn(process.execPath, args, {stdio:['pipe','pipe','ignore']})
    const lines = createInterface({input: child.stdout})
    agent = {child, lines: lines[Symbol.asyncIterator]()}
    const lost = () => { if (agent?.child === child) lock() }
    child.on('error', lost)
    child.stdin.on('error', lost)
    child.on('exit', lost)
  }
  const current = agent
  try {
    current.child.stdin.write(JSON.stringify(data) + '\n')
    const reply = await current.lines.next()
    if (current !== agent || reply.done) throw Error()
    return JSON.parse(reply.value)
  } catch {
    if (current === agent) lock()
    return {error:'Model process disconnected'}
  }
}

function write(request) {
  const line = JSON.stringify(request)
  if (Buffer.byteLength(line) > capacity) throw Error('Operator request too large')
  operator.write(line + '\n')
}

// Ordinary requests have no correlation ID. Hold exactly one until its
// reply arrives. Unsolicited vault traffic has its own ID and never waits
// behind a blocked CLI call, including lock during reprovisioning.
function command(request) {
  const result = queue.then(() => new Promise(resolve => {
    write(request)
    const timer = setTimeout(() => stop(1), timeout)
    pending = value => { clearTimeout(timer); pending = undefined; resolve(value) }
  }))
  queue = result.catch(() => {})
  return result
}

async function incoming() {
  const lines = createInterface({input: operator, crlfDelay: Infinity})
  for await (const line of lines) {
    const msg = JSON.parse(line)
    if (Number.isSafeInteger(msg?.inference)) {
      const id = msg.inference
      infer(msg.data).then(value => write({op:'bridge',id,value})).catch(() => stop(1))
    } else if (pending) pending(msg)
    else throw Error('Unexpected operator reply')
  }
  stop(0)
}

function proxy(client) {
  // deploy.exchange opens a fresh connection for each individual request.
  let input = ''
  client.setEncoding('utf8')
  client.setTimeout(timeout, () => client.destroy())
  client.on('error', () => client.destroy())
  client.on('data', function read(text) {
    input += text
    if (Buffer.byteLength(input) > capacity + 1) return client.destroy()
    if (!input.includes('\n')) return
    client.off('data', read)
    const failed = () => client.end('{"error":"Rejected operator command"}\n')
    let request
    try { request = JSON.parse(input) } catch { return failed() }
    if (!request || typeof request.op !== 'string' || request.op === 'bridge' ||
        (request.op === 'call' && request.id === 'vault' && !['status','lock'].includes(request.method))) return failed()
    command(request).then(value => client.end(JSON.stringify(value)+'\n'), failed)
  })
}

async function provision() {
  const grant = values.fixture ? {fixture:true} : await credentials(values.pi)
  if (!values.fixture) {
    for (const provider of Object.keys(grant)) {
      if (!values.allow.split(',').includes(provider)) delete grant[provider]
    }
  }
  const result = await command({op:'call',id:'vault',method:'provision',args:JSON.stringify(grant)})
  if (result?.value !== true) throw Error('Vault did not accept the grant')
}

async function start() {
  operator = createConnection(values.socket)
  await once(operator, 'connect')
  operator.on('error', () => stop(1))
  incoming().catch(() => stop(1))
  for (;;) {
    const list = await command({op:'list'})
    if (Array.isArray(list) && list.some(m => m.id === 'vault' && m.state === 'ready')) break
    await sleep(1000) // one readiness probe per second until Fleet starts the service
  }
  await provision()
  process.umask(0o177)
  server = createServer(proxy)
  server.listen(ctl)
  await once(server, 'listening')
  await chmod(ctl, 0o600)
  console.log('Relay bridge ready', values.fixture ? 'fixture' : 'live', ctl)
}

start().catch(() => {
  console.error('Relay bridge could not connect, provision or open the control socket')
  stop(1)
})

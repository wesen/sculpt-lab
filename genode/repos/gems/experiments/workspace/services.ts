import { configureStore, createSlice, type PayloadAction } from '@reduxjs/toolkit'
import { createApi, fakeBaseQuery } from '@reduxjs/toolkit/query/react'
import { useSelector } from 'react-redux'

export type Item = { url: string; title: string; note: string }
export type Offer = Pick<Item, 'url' | 'title'>
type Id = { generation: string; seq: number }
type Ack = Id & { error?: string }
export type Snapshot = { items: Item[]; revision: number; ack: Ack | null }
type Edit = { action: 'edit'; url: string; note: string }
type Command = ({action: 'save'} & Item) | Edit | {action: 'remove'; url: string}
export type Service = {
  name: string; version: number; status: 'running' | 'incomplete' | 'unresponsive' | 'exited'
  ram: number | null; ramAssigned: number | null; caps: number | null; capsAssigned: number | null
}
type Evaluation = Id & { text: string; request?: Edit }
type Notice = {revision: number; text: string}
type Envelope =
  | {topic: 'state'; value: Snapshot}
  | {topic: 'metrics'; value: {children: Service[]}}
  | {topic: 'notice'; value: Notice}
  | {topic: 'result'; value: Evaluation}
  | {topic: 'offer'; value: Offer}

declare global {
  const genode: {
    request(text: string): void
    publish(text: string): void
    identity(model: object, node: Element): boolean
    onstate?: (topic: string, rawJSONtext: string) => void
    log(text: string): void
  }
}

type Live = { state?: Snapshot; notice?: Notice; children?: Service[]; offer?: Offer }
const live = createSlice({
  name: 'live',
  initialState: {} as Live,
  reducers: {
    receive(data, {payload: packet}: PayloadAction<Envelope>) {
      switch (packet.topic) {
        case 'state': data.state = packet.value; break
        case 'metrics': data.children = packet.value.children; break
        case 'notice': data.notice = packet.value; break
        case 'offer': data.offer = packet.value; break
      }
    },
    reviewed(data) { delete data.offer },
  },
})

// Each Report/ROM pair carries its latest value. A second unresolved write
// on the same pair could erase the first. Keep one open operation per pair.
const generation = Array.from(crypto.getRandomValues(new Uint8Array(16)),
    b => b.toString(16).padStart(2, '0')).join('')
const encoder = new TextEncoder()
const reportBytes = 4096 // Genode::Reporter, including the final NUL

// Use the same public address for duplicate checks, review and persistence.
// Reject ambiguous authorities before URL can repair them (e.g. a backslash).
export function cleanLink(value: string) {
  const address = value.trim()
  if (!/^https?:\/\/[^/?#@\s]+(?:[/?#]|$)/i.test(address) ||
      /[\\\p{Cc}\p{Cf}\p{Cs}]/u.test(address)) throw Error('Invalid web address')
  const url = new URL(address)
  if (url.username || url.password) throw Error('Credentials in web address')
  return url.origin + url.pathname
}

export function cleanTitle(value: string) {
  return value.replace(/[\p{Cf}\p{Cs}]/gu, '').replace(/[\s\p{Cc}]+/gu, ' ').trim()
}

// Only native code provides the topic. In particular, parsing the external
// browser's text must never select a state, result or command handler.
function decode(topic: string, text: string): Envelope | undefined {
  if (typeof text !== 'string' || text.length >= reportBytes ||
      encoder.encode(text).length >= reportBytes) return
  try {
    const value = JSON.parse(text)
    if (!value || typeof value !== 'object' || Array.isArray(value)) return
    switch (topic) {
      case 'offer': {
        if (Object.keys(value).length !== 2 || typeof value.url !== 'string' ||
            typeof value.title !== 'string') return
        const url = cleanLink(value.url)
        const title = cleanTitle(value.title) || new URL(url).hostname
        return {topic, value: {url, title}}
      }
      case 'state':
        if (Number.isSafeInteger(value.revision) && Array.isArray(value.items))
          return {topic, value}
        break
      case 'metrics':
        if (Array.isArray(value.children)) return {topic, value}
        break
      case 'notice':
      case 'result':
        if (typeof value.text === 'string') return {topic, value}
        break
    }
  } catch {
    // A malformed report or URL must leave the live editor untouched.
    return
  }
}

const sequence = {request: 0, publish: 0}
type Response = {data: string} | {error: string}
type Channel = keyof typeof sequence
const pending: Partial<Record<Channel, (reply: Ack & {text?: string}) => void>> = {}

function submit(channel: Channel, fields: Command | {source: string; atRevision: number}) {
  return new Promise<Response>(resolve => {
    if (pending[channel]) return resolve({error: 'Waiting for the previous request.'})
    const seq = ++sequence[channel]
    const bytes = JSON.stringify({generation, seq, ...fields})
    if (encoder.encode(bytes).length >= reportBytes)
      return resolve({error: 'This entry is too long. Shorten the text and try again.'})
    pending[channel] = reply => {
      if (reply.generation !== generation || reply.seq !== seq) return
      delete pending[channel]
      if (reply.error) resolve({error: reply.error})
      else resolve({data: reply.text ?? ''})
    }
    genode[channel](bytes)
  })
}

export const services = createApi({
  baseQuery: fakeBaseQuery<string>(),
  endpoints: b => ({
    change: b.mutation<string, Command>({
      queryFn: command => submit('request', command),
    }),
    evaluate: b.mutation<string, {source: string; atRevision: number}>({
      queryFn: body => submit('publish', body),
    }),
  }),
})

export const store = configureStore({
  reducer: {live: live.reducer, [services.reducerPath]: services.reducer},
  middleware: g => g().concat(services.middleware),
})
export const useLive = () => useSelector((state: ReturnType<typeof store.getState>) => state.live)

export function consumeOffer(displayed: Offer) {
  // A second ROM update may already have replaced the displayed proposal.
  if (store.getState().live.offer === displayed) store.dispatch(live.actions.reviewed())
}

export function connect(root: Element) {
  if (!genode.identity(store, root)) throw Error('Unexpected application context')
  genode.onstate = (topic, text) => {
    const packet = decode(topic, text)
    if (!packet) return
    store.dispatch(live.actions.receive(packet))
    if (packet.topic === 'state') {
      if (!genode.identity(store, root)) throw Error('Application context changed')
      genode.log('collection revision=' + packet.value.revision + ' items=' + packet.value.items.length)
      if (packet.value.ack) pending.request?.(packet.value.ack)
    }
    if (packet.topic === 'result') {
      const reply = packet.value
      if (reply.generation !== generation || reply.seq !== sequence.publish || !pending.publish)
        return
      // Console output is data. Reconstruct only the documented edit operation
      // on an existing URL. Never forward an arbitrary action or identifier.
      const edit = reply.request
      if (edit) {
        if (edit.action !== 'edit' || typeof edit.note !== 'string' ||
            !store.getState().live.state?.items.some(i => i.url === edit.url)) {
          pending.publish({...reply, error: 'Unknown page in edit request.'})
          return
        }
        const finish = pending.publish
        submit('request', {action: 'edit', url: edit.url, note: edit.note}).then(response => {
          finish('error' in response ? {...reply, error: response.error} :
            {...reply, text: 'Note saved.'})
        })
      } else pending.publish(reply)
    }
  }
}

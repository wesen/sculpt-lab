import type { Database } from '../api'

// Limits from Slop pkg/rt/{limits,paths}.go. One envelope holds at least
// 4096 code units after worst-case JSON escaping and Report framing.
const docBytes = 256 * 1024
const assetBytes = 20 * 1024 * 1024
const encodedBytes = 4 * Math.ceil(assetBytes / 3)
const chunk = 4096
const root = 'data/users/local/relay/'
function check(ok: unknown, message: string): asserts ok {
  if (!ok) throw new Error(message)
}
function bytes(s: string) {
  // The standalone worker runs without DOM TextEncoder.
  let result = 0
  for (const c of s) {
    const n = c.codePointAt(0)!
    result += n < 128 ? 1 : n < 2048 ? 2 : n < 65536 ? 3 : 4
  }
  return result
}
function path(p: string, type: 'file' | 'doc' | 'collection') {
  check(typeof p === 'string' && bytes(p) <= 1000, 'store path')
  const parts = p.split('/')
  check(parts.length <= 16 && parts.every(s => bytes(s) <= 200 && s !== '.' && s !== '..' &&
    (type === 'file' ? /^[^\\\x00-\x1f]+$/u.test(s) : /^[A-Za-z0-9_.~:@+-]+$/.test(s))), 'store segment')
  if (type !== 'file') check(p.startsWith(root) && parts.length % 2 === Number(type === 'collection'), 'document scope')
  return p
}
function index(n: number) {
  check(Number.isSafeInteger(n) && n >= 0, 'store index')
  return n
}
function validate(payload: string) {
  const changes = JSON.parse(payload)
  check(Array.isArray(changes) && changes.length > 0, 'store changes')
  if (changes.length > 1) check(bytes(payload) <= docBytes, 'batch size')
  for (const { path: key, data } of changes) {
    path(key, 'doc')
    check(data === null || (typeof data === 'object' && !Array.isArray(data) &&
      bytes(JSON.stringify(data)) <= docBytes), 'document body')
  }
}

type Request = {
  op: string, kind: 'docs' | 'file' | 'asset', path: string, n: number, last: boolean,
  part: string, revision?: number, row: number, chat?: string, recent?: boolean
}
type Transfer = { kind: string, key: string, next: number, size: number, docs: string, header: number }
const insert = `INSERT OR REPLACE INTO relay_docs(path,body)
  SELECT json_extract(value,'$.path'),json_extract(value,'$.data') FROM json_each`

export function createStore(api: Database) {
  let active: Transfer | undefined
  async function write(r: Request) {
    const { kind, part, n, last } = r
    check(['docs','file','asset'].includes(kind), 'store kind')
    const key = kind === 'file' ? path(r.path, 'file') : ''
    check(typeof part === 'string' && part.length <= chunk && !part.includes('\0') &&
      (last || part.length) && typeof last === 'boolean', 'store chunk')
    const stream = n === 0 ? {kind, key, next: 0, size: 0, docs: '', header: 0} : active
    active = undefined
    check(stream && stream.kind === kind && stream.key === key && stream.next === n, 'store sequence')
    stream.size += bytes(part)
    if (kind === 'docs') {
      // Include room for the longest single path and [{"path":"","data":}].
      check(stream.size <= docBytes + 1000 + '[{"path":"","data":}]'.length, 'batch size')
      stream.docs += part
      if (last) {
        validate(stream.docs)
        if (!n) return api.query(insert + "(json_extract(?1,'$.part'))", {part})
      }
    } else {
      if (kind === 'asset') {
        if (n === 0) {
          const prefix = /^data:[a-z0-9.+_-]+\/[a-z0-9.+_-]+;base64,/i.exec(part)
          check(prefix, 'asset format')
          stream.header = prefix[0].length
        }
        const payload = n ? part : part.slice(stream.header)
        check(/^[A-Za-z0-9+/]*={0,2}$/.test(payload), 'asset encoding')
        const length = stream.size - stream.header
        if (last) check(length % 4 === 0 && length / 4 * 3 -
          (part.endsWith('==') ? 2 : part.endsWith('=') ? 1 : 0) <= assetBytes, 'asset size')
      }
      check(stream.size <= encodedBytes + chunk, 'file size')
    }
    await api.query("INSERT OR REPLACE INTO relay_stage VALUES(json_extract(?1,'$.n'),json_extract(?1,'$.part'))", {n, part})
    if (!last) {
      stream.next++
      active = stream
      return null
    }
    // Connections last one SDK call. Publish each batch or revision with one statement.
    if (kind === 'docs') return api.query(insert +
      "((SELECT group_concat(part,'') FROM (SELECT part FROM relay_stage ORDER BY n)))")
    return api.query("INSERT INTO relay_revisions(path) VALUES(json_extract(?1,'$.key')) RETURNING id", {key})
  }
  async function dispatch(r: Request) {
    if (r.op === 'write') return write(r)
    if (r.op === 'doc' || r.op === 'collection') {
      const single = r.op === 'doc'
      const key = path(r.path, r.op)
      const row = single ? 0 : index(r.row)
      check(row < 1000 && (r.chat === undefined || typeof r.chat === 'string'), 'store query')
      const start = index(r.n) * chunk
      const column = "json_extract(?1,'$.key')"
      const match = single ? 'path=' + column :
        `instr(path,${column}||'/')=1 AND instr(substr(path,length(${column})+2),'/')=0`
      const filter = r.chat === undefined ? '' : " AND json_extract(body,'$.chat')=json_extract(?1,'$.chat')"
      const order = r.recent ? "json_extract(body,'$.updated') DESC, path" : "path"
      return api.query(`SELECT json_object('path',path,'part',substr(body,1+${start},${chunk}),
        'more',length(body)>${start + chunk}) FROM relay_docs WHERE ${match}${filter}
        ORDER BY ${order} LIMIT 1 OFFSET ${row}`, {key, chat:r.chat})
    }
    const key = r.kind === 'asset' ? '' : path(r.path,'file')
    const revision = r.revision === undefined ? null : index(r.revision)
    if (r.op === 'restore') {
      check(key && revision, 'file reference')
      const result = await api.query(`INSERT OR REPLACE INTO relay_heads SELECT path,id FROM relay_revisions
        WHERE path=json_extract(?1,'$.key') AND id=json_extract(?1,'$.revision') RETURNING rev`, {key,revision})
      check(result, 'missing revision')
      return result
    }
    check(r.op === 'read' && (key || revision), 'store operation')
    return api.query(`SELECT json_object('part',p.part,'revision',p.rev,
      'more',EXISTS(SELECT 1 FROM relay_parts WHERE rev=p.rev AND n=p.n+1))
      FROM relay_parts p JOIN relay_revisions r ON r.id=p.rev
      LEFT JOIN relay_heads h ON h.path=r.path
      WHERE r.path=json_extract(?1,'$.key') AND p.n=json_extract(?1,'$.n')
      AND p.rev=coalesce(json_extract(?1,'$.revision'),h.rev)`, {key, revision, n:index(r.n)})
  }
  return async (request: object) => dispatch(request as Request)
}

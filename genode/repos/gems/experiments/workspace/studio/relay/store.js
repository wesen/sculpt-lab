(() => {
  'use strict'
  const request = r => window.relayCall('store', r)
  // One store operation owns all its Report fragments, even when Relay
  // issues concurrent queries or saves several independent documents.
  let tail = Promise.resolve()
  function serial(fn) {
    const job = tail.then(fn)
    tail = job.catch(() => {})
    return job
  }
  function write(kind, path, text) {
    return serial(async () => {
      if (typeof text !== 'string') throw Error('store text')
      for (let i = 0, n = 0; ; n++) {
        let end = Math.min(text.length, i + 4096)
        if (end < text.length && /[\uD800-\uDBFF]/.test(text[end-1])) --end
        const last = end === text.length
        const value = await request({op:'write', kind, path, n, part:text.slice(i, end), last})
        if (last) return value
        i = end
      }
    })
  }
  async function read(query) {
    const parts = []
    for (let n = 0; ; n++) {
      const item = await request({...query, n})
      if (!item) {
        if (n) throw Error('missing store chunk')
        return null
      }
      parts.push(item.part)
      if (!item.more) return {path:item.path, text:parts.join('')}
      if (item.revision) query.revision = item.revision
    }
  }
  const images = new Map()
  const assets = {
    url: id => images.get(String(id)),
    async upload(blob, options) {
      const contentType = options?.type || blob.type || 'application/octet-stream'
      const url = await new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onerror = () => reject(reader.error)
        reader.onload = () => resolve(reader.result)
        reader.readAsDataURL(blob.slice(0, blob.size, contentType))
      })
      return assets.uploadURL(url)
    },
    async uploadURL(url) {
      const contentType = /^data:([^;]+);base64,/.exec(url)?.[1]
      if (!contentType) throw Error('expected a base64 data URL')
      const id = String(await write('asset', '', url))
      images.set(id, url)
      return {id, contentType, url}
    }
  }
  async function snapshot(query) {
    const item = await read(query)
    const id = (item?.path || query.path).split('/').pop()
    const data = item ? JSON.parse(item.text) : undefined
    if (data?.asset && !assets.url(data.asset)) {
      const image = await read({op:'read',kind:'asset', revision:Number(data.asset)})
      if (image) images.set(String(data.asset), image.text)
    }
    return {id, exists:!!item, data:() => data}
  }
  function collection(path, options = {}, limit = 1000) {
    return {
      orderBy(field, direction) {
        if (field !== 'updated' || direction !== 'desc') throw Error('unsupported order')
        return collection(path, {...options, recent:true}, limit)
      },
      where(field, op, chat) {
        if (field !== 'chat' || op !== '==' || typeof chat !== 'string') throw Error('unsupported filter')
        return collection(path, {...options, chat}, limit)
      },
      limit(n) {
        if (!Number.isInteger(n) || n < 1 || n > 1000) throw Error('query limit')
        return collection(path, options, n)
      },
      get: () => serial(async () => {
        const docs = []
        for (let row = 0; row < limit; row++) {
          const doc = await snapshot({op:'collection', path, row, ...options})
          if (!doc.exists) break
          docs.push(doc)
        }
        return {docs, size:docs.length}
      })
    }
  }
  const commit = changes => write('docs', '', JSON.stringify(changes))
  const db = {
    doc: path => ({
      set: data => commit([{path,data}]),
      delete: () => commit([{path,data:null}]),
      get: () => serial(() => snapshot({op:'doc',path}))
    }),
    collection, commit
  }
  const files = {
    write: (path, text) => write('file', path, text),
    read: (path, revision) => serial(async () => {
      const item = await read({op:'read', kind:'file', path, revision})
      if (!item) throw Error('missing revision')
      return item.text
    }),
    restore: (path, revision) => serial(() => request({op:'restore', kind:'file', path, revision}))
  }
  const user = {id: async () => 'local', me: async () => ({id:'local'})}
  window.relayStore = {db, user, files, assets}
})()

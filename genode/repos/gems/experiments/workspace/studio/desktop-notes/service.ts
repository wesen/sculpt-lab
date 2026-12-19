import type {Database} from '../api'
import {createStore} from '../relay/store'

type Note = {text:string, at:number, read:boolean}
type Doc = {id:string, body:Note}
type Result = {id?:string, unread:number}
type Action = {
  requires:'admin'|'interact'
  run(ctx:{now:number,fail:(code:string, message:string)=>never}, args:{text?:string}):Result
}
type Actor = {actions:Record<string, Action>}
type Install = (use:(name:string)=>unknown, defineActor:(actor:Actor)=>void)=>void
type API = Database & { badge(n:number):Promise<{error?:string}> }
type FilePart = {op:'read'|'write', path:string, kind:'file'}
type Request = { op:'file', payload:FilePart } | { op:'read', offset:number } | { op:'action', name:string, text?:string, confirmed?:boolean }

// Fleet serializes calls. Only this actor may change the private table.
export const createService = (install:Install) => (api:API) => {
  const store = createStore(api)
  let saved = new Map<string, Note>()
  let rows:Doc[] = []
  let unread = 0
  let quick = 0
  let loaded = false

  async function publish() {
    rows = Array.from(saved, ([id,body]) => ({id,body}))
    unread = rows.filter(d=>!d.body.read).length
    const receipt = await api.badge(unread)
    if (receipt.error) throw Error(receipt.error)
  }
  async function snapshot() {
    if (!loaded) {
      // One note per Records scalar. A single collection may exceed a Report.
      let after = ''
      while (true) {
        const row = await api.query<Doc|null>(`SELECT json_object('id',id,'body',json(body))
          FROM notes WHERE id>json_extract(?1,'$.after') ORDER BY id LIMIT 1`, {after})
        if (!row) break
        saved.set(row.id,row.body)
        after = row.id
      }
      await publish()
      loaded = true
    }
    return {unread, count:saved.size, quick}
  }

  async function act(request:Extract<Request,{op:'action'}>) {
    // Slop's synchronous actor gets a working collection for just this call.
    // Its writes remain local until the corresponding SQLite statement returns.
    const pending = new Map(saved)
    const docs = (all:boolean) => {
      const result = Array.from(pending, ([id,body]) => ({id,body})).filter(d=>all || !d.body.read)
      return {docs:result,size:result.length}
    }
    const db = {
      collection(name:string) {
        if (name !== 'notes') throw Error('unknown collection')
        return {
          get:()=>docs(true),
          where(field:string, op:string, read:boolean) {
            if (field!=='read' || op!=='==' || read!==false) throw Error('unknown query')
            return {get:()=>docs(false)}
          }
        }
      },
      doc(path:string) {
        if (!/^notes\/n[a-z0-9]+$/.test(path)) throw Error('note path')
        const id = path.slice(6)
        return {
          set:(note:Note)=>pending.set(id,note),
          update:(change:Partial<Note>)=>pending.set(id,{...pending.get(id)!, ...change}),
          delete:()=>pending.delete(id)
        }
      }
    }
    let proposed:number | undefined
    const desktop = {
      state(name:string) {
        if (name!=='unread') throw Error('unknown state')
        return {set:(n:number)=>{proposed=n}}
      }
    }
    let actor!:Actor
    install(name=>({db,desktop})[name as 'db'|'desktop'], definition=>{actor=definition})
    const {name, text} = request
    if (!Object.hasOwn(actor.actions,name)) throw Error('unknown action')
    const action = actor.actions[name]
    if (action.requires==='admin' && request.confirmed!==true) throw Error('confirm deletion')
    const result = action.run({now:Date.now(),fail(_code,message){throw Error(message)}}, {text})
    if (result.unread!==proposed || proposed!==docs(false).size) throw Error('unread mismatch')
    switch (name) {
      case 'add':
        await api.query(`INSERT INTO notes VALUES(json_extract(?1,'$.id'),json_extract(?1,'$.body'))`,
          {id:result.id,body:JSON.stringify(pending.get(result.id!))})
        break
      case 'markAllRead':
        await api.query("UPDATE notes SET body=json_set(body,'$.read',json('true')) WHERE NOT json_extract(body,'$.read')")
        break
      case 'deleteAll':
        await api.query('DELETE FROM notes')
        break
      default: throw Error('unsupported mutation')
    }
    saved = pending
    await publish()
    return result
  }

  return {
    snapshot,
    methods:{quick:()=>++quick},
    notes(r:Request) {
      if (r.op==='action') return act(r)
      if (r.op==='file') {
        const part = r.payload
        if (part.kind!=='file' || part.path!=='notes.md' || !['read','write'].includes(part.op))
          throw Error('private notes export only')
        return store(part)
      }
      if (r.op!=='read' || !Number.isSafeInteger(r.offset) || r.offset<0) throw Error('notes request')
      // Two 2,000-unit notes at six escaped bytes per unit plus envelope fit 32 KiB.
      return {items:rows.slice(r.offset,r.offset+2), count:rows.length, quick, unread}
    }
  }
}

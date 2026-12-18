// protocol.js is included by the bundler for both JS environments.
declare const protocol: {
  fits(text:string):boolean
  valid(value:unknown):boolean
  maxGeneration:string
}
export const fits = protocol.fits
type Id = { generation:string; seq:number }
export type Note = { revision:number; body:string; ack:Id|null }
export type State = Note & { boot:string; writer:string; rejection?:Id & {error:string} }
export type Save = Id & {action:'save'; boot:string; baseRevision:number; body:string}

export const validId = (id:unknown):id is string =>
  typeof id === 'string' && /^[A-Za-z0-9_-]{1,32}$/.test(id)
const natural = (n:unknown):n is number => Number.isSafeInteger(n) && Number(n)>=0
const max = {generation:protocol.maxGeneration,seq:Number.MAX_SAFE_INTEGER}
export function room(body:string) {
  return typeof body === 'string' && !/\p{Cs}/u.test(body) && fits(JSON.stringify({
    revision:Number.MAX_SAFE_INTEGER, body, ack:max,
    boot:max.generation,writer:max.generation,rejection:{...max,error:'conflict'}
  }))
}
export function state(text:string):State {
  const s = JSON.parse(text)
  if (!s || !fits(text) || !natural(s.revision) || !room(s.body) ||
      !validId(s.boot) || !(s.writer==='' || validId(s.writer)) ||
      !(s.revision===0 ? s.ack===null && s.body==='' : protocol.valid(s.ack)) ||
      (s.rejection!==undefined && (!protocol.valid(s.rejection) ||
        !['conflict','full'].includes(s.rejection.error)))) throw Error('Invalid Notes snapshot')
  return s
}
export function command(s:State, seq:number, body:string):Save {
  return {action:'save',boot:s.boot,generation:s.writer,seq,baseRevision:s.revision,body}
}
export function reduce(s:State, request:Save):State | undefined {
  if (!request || request.action!=='save' || request.boot!==s.boot ||
      !protocol.valid(request) || request.generation!==s.writer ||
      !natural(request.baseRevision) || typeof request.body!=='string') return
  const {generation,seq,body}=request
  if (s.ack?.generation===generation && seq<=s.ack.seq) return s
  if (s.rejection?.generation===generation && seq<=s.rejection.seq) return s
  const error = request.baseRevision!==s.revision ? 'conflict' :
    !room(body) || !natural(s.revision+1) ? 'full' : ''
  if (error) return {...s,rejection:{generation,seq,error}}
  return {boot:s.boot,writer:s.writer,body,revision:s.revision+1,ack:{generation,seq}}
}

import {fits,reduce,state,validId,type State} from './model'
let current:State
let boot:string
function publish(event:string) {
  const s=current
  return [event==='save'?'commit':'state', JSON.stringify(s),
    'notes '+event+' revision='+s.revision+' seq='+(s.ack?.seq??0)]
}
export default function receive(topic:string, text:string) {
  if (topic==='boot') { boot=text; return }
  if (topic==='restore') {
    if (!validId(boot)) throw Error('Missing service generation')
    const {body,revision,ack}=text==='' ? {body:'',revision:0,ack:null} : state(text)
    current={boot,writer:'',body,revision,ack}
    return publish('restore')
  }
  if (topic!=='request' || !fits(text)) return
  let r
  try { r=JSON.parse(text) } catch { return }
  if (!r || r.boot!==boot || !validId(r.generation)) return
  // Only the sole routed Report session can attach. An old command surviving
  // a service restart cannot answer the new boot challenge.
  if (r.action==='attach') {
    current={...current,writer:r.generation,rejection:undefined}
    return publish('attach')
  }
  const next=reduce(current,r)
  if (!next) return
  if (next===current) return publish('replay')
  current=next
  return publish(next.rejection?.error??'save')
}

import {command,state} from './model'
let boot='', stage=0
const generation='probe18'
const body='Field notes\n\nAtlas on base-hw.\nOne document, two independent processes. ✓'
export default function probe(topic:string,text:string) {
  if (topic!=='state') return
  const s=state(text)
  function send(value:unknown,label:string) {
    return ['request',JSON.stringify(value),'probe '+label+' revision='+s.revision]
  }
  if (s.boot!==boot) {
    if (stage<2 ? s.revision!==0 : s.revision!==1 || s.body!==body || s.ack?.seq!==2)
      throw Error('inconsistent recovery')
    boot=s.boot
    return send({action:'attach',boot,generation},'bind '+stage)
  }
  if (s.writer!==generation) return
  switch (stage++) {
    case 0: return send(command(s,1,body),'before')
    case 1: return send(command(s,2,body),'after')
    case 2: return send({...command(s,2,body),baseRevision:0},'duplicate')
    case 3:
      if (s.revision!==1 || s.ack?.seq!==2) throw Error('duplicate applied')
      return send({...command(s,3,'wrong'),baseRevision:0},'conflict')
    case 4:
      if (s.revision!==1 || s.body!==body || s.rejection?.error!=='conflict')
        throw Error('stale edit applied')
      return ['','','NOTES PASS revision=1 saved_seq=2 before after replay conflict']
  }
}

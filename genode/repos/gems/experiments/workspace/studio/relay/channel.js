// A Blink window has exactly one Report client and one response signal.
;(() => {
  'use strict'
  const encoder=new TextEncoder()
  let tail=Promise.resolve(),reply
  genode.onstate=(topic,text)=>{
    if(topic==='changed'){window.notesChanged?.();return}
    if(topic!=='state'||!reply)return
    const {resolve,reject}=reply
    reply=null
    try{
      const {value,error}=JSON.parse(text)
      if(error)reject(Error(error))
      else resolve(value)
    }catch(e){reject(e)}
  }
  window.relayCall=(target,payload)=>{
    const request=tail.then(()=>new Promise((resolve,reject)=>{
      const body=JSON.stringify({op:'relay',target,payload})
      if(encoder.encode(body).length>=65536)throw Error('report size')
      reply={resolve,reject}
      genode.request(body)
    }))
    tail=request.catch(()=>{})
    return request
  }
  addEventListener('error',e=>genode.log('document error line='+e.lineno+' col='+e.colno+' type='+e.error?.name))
  addEventListener('unhandledrejection',e=>genode.log('document rejection type='+e.reason?.name))
})()

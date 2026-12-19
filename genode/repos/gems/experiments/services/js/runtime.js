// Bundled with a trusted handle() and start(). No network or filesystem globals.
(() => {
  'use strict'
  let host
  let pending
  function log(message) { host('log',0,message) }
  function call(value) {
    return new Promise((resolve,reject)=>{
      if (pending) return reject(Error('busy'))
      if (!host('call',0,JSON.stringify(value))) return reject(Error('request size'))
      pending={resolve,reject}
    })
  }
  function reply(token,value) {
    if (!host('reply',token,JSON.stringify(value))) host('reply',token,'{"error":"reply size"}')
  }

  /* application */

  return (topic,text)=>{
    if (topic==='response') {
      const current=pending
      pending=undefined
      if (!current) return
      try {current.resolve(JSON.parse(text))} catch {current.reject(Error('invalid reply'))}
    } else if (topic==='control'||topic==='inbox') {
      port(topic,JSON.parse(text))
    } else if (topic==='child_exit') {
      supervise(text)
    } else if (topic==='alarm') {
      background()
    } else if (topic==='start') {
      host=globalThis.host
      start(text).catch(e=>log('FAIL '+e.message))
    } else if (topic==='operator') {
      let op
      try {op=JSON.parse(text)} catch {return host('ack',0,'{"error":"invalid operator frame"}')}
      if(op.op==='bridge')return bridgeReply(op)
      Promise.resolve().then(()=>manage(op)).then(
        value=>host('ack',0,JSON.stringify(value)),()=>host('ack',0,'{"error":"package rejected"}'))
    } else if (topic.startsWith('GET ') || topic.startsWith('POST ')) {
      serve(topic,text).catch(()=>host('http',400,'{"error":"invalid request"}'))
    } else {
      Promise.resolve().then(()=>handle(JSON.parse(text),Number(topic))).then(
        value=>reply(Number(topic),value),()=>reply(Number(topic),{error:'invalid request'}))
    }
  }
})()

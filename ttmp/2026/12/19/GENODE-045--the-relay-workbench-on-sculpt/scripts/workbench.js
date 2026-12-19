// Diagnostic ROM. Use known local inputs with the explicit fixture provider.
;(() => {
  const log=s=>genode.log('G045 '+s)
  const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))
  async function wait(done){
    const start=performance.now()
    while(!done()){
      if(performance.now()-start>30000)throw Error('deadline')
      await sleep(100)
    }
  }
  async function test(){
    await wait(()=>window.__relay?.ready)
    const all=()=>Array.from(S.objs.values())
    const prior=all().find(o=>o.type==='chat'&&o.title==='Guest inspection')
    if(prior){
      if(!prior.loaded)await ST.loadMsgs(prior)
      log('restore messages='+prior.msgs.length+' branches='+prior.msgs[1]?.branches.length+' widget='+all().some(o=>o.type==='widget')+' doc='+all().some(o=>o.type==='doc'))
      if(window.test43)await window.test43()
      return
    }
    if(!AG.available||!document.body.innerText.includes('Fixture'))return
    const c=all().find(o=>o.type==='chat')
    c.title='Guest inspection'
    c.auto=false
    async function send(text){
      sendUser(c,text)
      await wait(()=>!c.run)
      log('turn='+c.msgs.length+' '+c.msgs.at(-1).status)
    }
    await send('Measure the current guest')
    regenerate(c,c.msgs.at(-1))
    await wait(()=>!c.run)
    log('regenerate='+c.msgs[1].branches.length)
    await send('[tool:show_widget] '+JSON.stringify({kind:'stats',title:'Experiment configuration',
      props:{items:[{label:'Virtual CPUs',value:'2'},{label:'Memory',value:'12 GiB'},{label:'Window',value:'1440 × 900'}]}}))
    log('widget='+all().some(o=>o.type==='widget'))
    await send('[tool:create_doc] '+JSON.stringify({title:'Sculpt field notes',sections:[{heading:'Boot'},{heading:'Presentation'}]}))
    const doc=all().find(o=>o.type==='doc')
    if(doc)await send('[tool:write_doc_section] '+JSON.stringify({id:doc.id,heading:'Boot',markdown:'The guest runs base-hw with two virtual CPUs. Atlas mounts the Relay window at 1440 × 900.'}))
    const other=newChat()
    other.title='Second session'
    other.auto=false
    sendUser(other,'A second conversation')
    await wait(()=>!other.run)
    openTab('chat',c.id)
    log('workbench chats='+all().filter(o=>o.type==='chat').length+' doc='+!!doc)
    await sleep(1000)
    if(window.test43)await window.test43()
    if(window.test47)await window.test47(c,send)
    if(window.test46)await window.test46()
  }
  test().catch(e=>log('failed '+e.name+' at '+(e.stack||'').split('\n')[1]))
})()

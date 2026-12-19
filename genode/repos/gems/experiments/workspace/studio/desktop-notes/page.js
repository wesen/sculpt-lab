(() => {
  'use strict'
  const $ = id => document.getElementById(id)
  const send = request => window.relayCall('notes', request)
  const fail = e => {
    $('error').textContent = e.message || String(e)
    $('error').hidden = false
    genode.log('Notes operation failed')
  }
  let route = '/', quick = 0, rows = [], notify, tail = Promise.resolve()
  function navigate(path) {
    route = path
    $('transfer').hidden = true
    $('mode').textContent = path === '/quick' ? 'Quick note' : 'Reading a note'
    dispatchEvent(new Event('notesroute'))
    if (path === '/' || path === '/quick') $('text').focus()
  }
  function serial(fn) {
    const job = tail.then(fn)
    tail = job.catch(fail)
    return job
  }
  async function refresh() {
    const next = []
    let result
    do {
      result = await send({op:'read',offset:next.length})
      next.push(...result.items)
    } while (next.length < result.count)
    rows = next
    notify({docs:rows.map(({id,body})=>({id,data:()=>body}))})
    if (quick !== result.quick) {
      quick = result.quick
      navigate('/quick')
    }
    genode.log('Notes ready total='+rows.length+' unread='+result.unread)
  }
  const call = (name,args={}) => serial(async () => {
    $('error').hidden = true
    // Apply the actor's text boundary before the first Report as well.
    if (name==='add') args.text = args.text.trim().slice(0,2000)
    const result = await send({op:'action',name,...args})
    if (route === '/quick' && name === 'add') navigate('/')
    await refresh()
    return result
  })
  window.notesChanged = () => { if (notify) void serial(refresh) }
  window.notesPage = {
    route:()=>route, navigate, call,
    subscribe(fn) { notify = fn; window.notesChanged() }
  }
  $('back').onclick = () => navigate('/')
  $('quick').onclick = () => navigate('/quick')
  for (const name of Object.keys(window.notesTemplates)) {
    $('template').add(new Option(name[0].toUpperCase()+name.slice(1),name))
  }
  $('template').onchange = e => {
    const text = window.notesTemplates[e.target.value]
    if (text) void call('add',{text})
    e.target.value = ''
  }
  function transfer(mode) {
    const input = mode === 'import'
    const remove = mode === 'delete'
    $('transfer').hidden = false
    $('transfer-title').textContent = input ? 'Paste text or Markdown' : remove ? 'Delete every note?' : 'notes.md'
    const content = $('content')
    content.hidden = remove
    content.readOnly = !input
    content.value = input || remove ? '' : [...rows].sort((a,b)=>a.body.at-b.body.at)
      .map(d=>'- '+d.body.text).join('\n')+'\n'
    $('archive').hidden = remove
    $('archive').textContent = input ? 'Load saved notes.md' : 'Save notes.md'
    $('archive').onclick = async () => {
      try {
        $('error').hidden = true
        if (input) {
          content.value = await window.notesFiles.read('notes.md')
          $('transfer-title').textContent = 'Saved notes.md · select up to 2,000 characters per note'
          content.focus()
        } else {
          const revision = await window.notesFiles.write('notes.md',content.value)
          $('transfer-title').textContent = 'Saved private notes.md · revision '+revision
        }
      } catch (e) { fail(e) }
    }
    $('choose').hidden = !input
    $('apply').textContent = input ? 'Add note' : remove ? 'Delete all' : 'Select all'
    $('apply').onclick = async () => {
      if (input) await call('add',{text:content.selectionStart===content.selectionEnd ?
        content.value : content.value.slice(content.selectionStart,content.selectionEnd)})
      else if (remove) await call('deleteAll',{confirmed:true})
      else {content.select(); return}
      $('transfer').hidden = true
    }
    if (input) content.focus()
    if (!input && !remove) content.select()
  }
  for (const mode of ['import','export','delete']) $(mode).onclick = () => transfer(mode)
  $('cancel').onclick = () => { $('transfer').hidden = true }
  $('choose').onclick = () => $('input').click()
  async function importFiles(files) {
    for (const file of files) {
      if (!/\.(md|txt)$/i.test(file.name)) throw Error('Choose Markdown or text files')
      await call('add',{text:await file.text()})
    }
    $('transfer').hidden = true
  }
  $('input').onchange = async e => {
    try { await importFiles(e.target.files) }
    catch (e) { fail(e) }
    finally { $('input').value = '' }
  }
  document.addEventListener('dragover', e=>e.preventDefault())
  document.addEventListener('drop', e=>{
    e.preventDefault()
    const drop = e.dataTransfer
    if (drop.files.length) void importFiles(drop.files).catch(fail)
    else void call('add',{text:drop.getData('text/plain')})
  })
})()

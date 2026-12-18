async function start(role) {
  const name=role==='svc_alpha'?'alpine':'tidal'
  let matches=await call({op:'search',q:name})
  if(!matches.items) throw Error('search '+JSON.stringify(matches))
  if(matches.total) {
    const doc=await call({op:'get',id:matches.items[0].id})
    if(doc.revision!==2 || doc.body!==name+' revised ✓') throw Error('restore')
    log('SQL RESTORE PASS '+name+' revision='+doc.revision)
    return
  }
  const first=await call({op:'create',folder:'Field',title:"A reader's notes",body:name+' original'})
  if(first.revision!==1) throw Error('create '+JSON.stringify(first))
  const next=await call({...first,op:'save',body:name+' revised ✓'})
  const stale=await call({...first,op:'save',body:'discard'})
  const search=await call({op:'search',q:name+' revised'})
  const old=await call({op:'search',q:name+' original'})
  const bad=await call({...next,op:'save',body:'x'.repeat(2049)})
  const health=await call({op:'check'})
  if(next.revision!==2 || stale.error!=='conflict'||stale.current.id!==first.id ||
     search.total!==1 || old.total!==0 || bad.error!=='field size'||health.integrity!=='ok')
    throw Error('transaction '+JSON.stringify({stale,search,old,bad,health}))
  log('SQL PASS '+name+' revision=2 conflict=yes fts=1 old=0 rejected=2049 integrity=ok')
}

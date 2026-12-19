// Diagnostic ROM only. Standalone with no model credentials, fixture or network.
;window.test43 = async function() {
  try {
    while (!window.__relay?.ready) await new Promise(resolve=>setTimeout(resolve,100))
    const {db,files,assets}=window.relayStore
    const a=ST.path('probe43','note'), b=ST.path('probe43','image')
    const file='exports/probe43.md'
    const text='月🌗'.repeat(3000)
    const url='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
    const prior=await db.doc(a).get()
    if (!prior.exists) {
      const asset=(await assets.uploadURL(url)).id
      const one=await files.write(file,'first')
      const two=await files.write(file,'second')
      await files.restore(file,one)
      await db.commit([{path:a,data:{text,two}},{path:b,data:{asset}}])
    }
    const snapshot=await db.collection(ST.path('probe43')).get()
    if (snapshot.size!==2) throw Error('row count')
    const note=snapshot.docs.find(d=>d.id==='note').data()
    const image=snapshot.docs.find(d=>d.id==='image').data()
    if (note.text!==text || assets.url(image.asset)!==url) throw Error('image or text')
    if (await files.read(file)!=='first' || await files.read(file,note.two)!=='second') throw Error('revision')
    genode.log('G043 '+(prior.exists?'restore':'write')+' docs=2 image=true revisions=2 units='+text.length)
  } catch(e) { genode.log('G043 failed '+e.message.slice(0,64)) }
}

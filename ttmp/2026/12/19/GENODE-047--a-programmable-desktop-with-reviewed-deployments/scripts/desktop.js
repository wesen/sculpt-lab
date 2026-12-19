// Invoked by the fixture-only diagnostic ROM, after the workspace test.
;window.test47=async function(chat,send){
  const mark=text=>genode.log('G047 '+text)
  for(const source of ['tasks','documents','notebook','monitor']){
    try {
      const result=await window.relayCall('desktop',{source})
      mark(source+' '+(source==='monitor'?'apps='+result.apps.length+' report='+result.report.length:
        source==='documents'?'names='+result.length:'total='+result.total))
    }catch(e){mark(source+' unavailable '+e.name)}
  }
  const proposal={source:'dashboard',title:'Component ledger',metrics:['memory','capabilities','calls']}
  for(const bad of [{source:'install'},{...proposal,metrics:['secret']}]){
    try{await window.relayCall('desktop',bad);mark('unexpected success')}
    catch{mark('refused '+bad.source)}
  }
  await send('[tool:propose_dashboard] '+JSON.stringify({title:proposal.title,metrics:proposal.metrics}))
  mark('proposal sent')
}

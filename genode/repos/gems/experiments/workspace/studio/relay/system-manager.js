// The page supplies data only. Fleet compiles the template into its own ROM.
async function systemAction(a,r){
  const sources={tasks:['tasks','summary'],notebook:['notebook','summary'],
    documents:['files','list','/data/Documents'],monitor:['monitor','sample']}
  if(Object.hasOwn(sources,r.source)){
    const [id,method,args=null]=sources[r.source]
    return JSON.parse(await invoke(a,id,method,args))
  }
  if(r.source!=='dashboard')throw Error('desktop operation')
  const {title,metrics}=r
  if(typeof title!=='string'||!title.trim()||title.length>48||!Array.isArray(metrics)||!metrics.length||
    metrics.some(m=>!['memory','capabilities','calls'].includes(m))||
    new Set(metrics).size!==metrics.length)throw Error('dashboard settings')
  const pkg={...dashboardTemplate,title:title.trim(),metrics,origin:'dashboard'}
  if(installed.has(pkg.id)||staged.has(pkg.id))throw Error('dashboard already installed or pending')
  plan(pkg)
  const offer=await manage({op:'stage',package:pkg})
  if(offer.error)throw Error(offer.error)
  return {...offer,review:'Open Atlas → Review to install or decline.'}
}

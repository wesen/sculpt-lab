// Only validated identifiers and integers enter the config. Package code stays out of HID.
const validName=s=>typeof s==='string'&&/^[a-z][a-z0-9_]{0,31}$/.test(s)
const scalar=(type,v)=>type==='null'?v===null:typeof v===type&&(type!=='number'||Number.isFinite(v))
const scalarTypes=['null','number','string','boolean']
const record=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
function signature(type){
  return scalarTypes.includes(type)||record(type)&&Object.keys(type).length>0&&
    Object.entries(type).every(([key,t])=>validName(key)&&scalarTypes.includes(t))
}
function matches(type,value){
  if(!record(type))return scalar(type,value)
  return record(value)&&Object.keys(value).length===Object.keys(type).length&&
    Object.entries(type).every(([k,t])=>Object.hasOwn(value,k)&&scalar(t,value[k]))
}
function check(p){
  if(!validName(p.id)||p.id.endsWith('_ui')||!Number.isSafeInteger(p.version)||p.version<1||
     typeof p.title!=='string'||!p.title.trim()||p.title.length>48||
     !['private','none'].includes(p.database)||typeof p.window!=='boolean'||typeof p.network!=='boolean'||
     !Number.isSafeInteger(p.resources?.ram)||p.resources.ram<64||
     !Number.isSafeInteger(p.resources.caps)||p.resources.caps<1024||
     !Array.isArray(p.imports)||!p.imports.every(n=>typeof n==='string'&&n.split('.').length===2&&n.split('.').every(validName))||
     p.optional!==undefined&&(!Array.isArray(p.optional)||!p.optional.every(n=>p.imports.includes(n)))||
     !p.exports||Array.isArray(p.exports)||typeof p.exports!=='object'||
     !Object.entries(p.exports).every(([name,s])=>validName(name)&&signature(s?.args)&&signature(s?.result))||
     !['service','view','css','html','schema'].every(k=>typeof p[k]==='string'))throw Error('manifest')
  try{new Function(p.service)}catch(e){throw Error('service.js · '+e.message)}
  if(p.window)try{new Function('React',p.view)}catch(e){throw Error('view.js · '+e.message)}
}
function permissions(p){
  return JSON.stringify([p.id,p.database,p.schema,p.resources,p.network,p.window,p.imports,p.optional,p.exports])
}
function graph(entries){
  const services=['CPU','PD','LOG','ROM','RM','Timer','Rtc','Report','Gui','Nic']
  const out=['config','+ parent-provides',...services.map(s=>'  + service '+s),
    '+ report | ids: yes | child_ram: yes | child_caps: yes | buffer: 64K']
  let ram=0,caps=0,nics=0
  for(const {pkg:p,epoch} of entries){
    if(p.network)nics++
    const component=(ui,r,c)=>{
      ram+=r
      caps+=c
      const name=p.id+(ui?'_ui':'')
      out.push('+ start '+name+' | version: '+epoch+' | ram: '+r+'M | caps: '+c,
        '  + binary '+(ui?'blink_window':'js_service'))
      if(!ui)out.push('  + provides | + service Report')
      out.push('  + route')
      const route=(name,target='parent')=>out.push('    + service '+name+' | + '+target)
      route('ROM | label: config','parent | label: '+(ui?'notes':p.network?'web':'service')+'.config')
      if(ui){
        if(['relay','desktop_notes','relay_preview'].includes(p.id)){
          route('ROM | label: index.html','parent | label: '+p.id+'.html')
          route('ROM | label: role','parent | label: '+p.id+'.role')
        }
        route('Gui')
        route('Report | label: call','child '+p.id)
      }else{
        route('ROM | label: libc.lib.so','parent | label: worker_libc.lib.so')
        route('ROM | label: role','parent | label: '+(p.network?'web':'worker')+'.role')
        route('Report | label: control')
        if(p.database==='private'||p.id==='files')route('Report | label: call')
        if(p.network)route('Nic')
      }
      for(const name of services.slice(0,7))route(name)
    }
    component(false,p.resources.ram,p.resources.caps)
    if(p.window)component(true,704,2048)
  }
  // Parent budget 5 GiB / 22,528 caps. Six 704 MiB views and nine workers fit with one init reserve.
  if(ram>5120-64||caps>22528-1024||nics>1)throw Error('fleet capacity')
  return out.concat('-','').join('\n')
}

// Only validated identifiers and integers enter the config. Package code stays out of HID.
const validName=s=>typeof s==='string'&&/^[a-z][a-z0-9_]{0,31}$/.test(s)
const scalar=(type,v)=>type==='null'?v===null:typeof v===type&&(type!=='number'||Number.isFinite(v))
function check(p){
  const types=['null','number','string','boolean']
  if(!validName(p.id)||p.id.endsWith('_ui')||!Number.isSafeInteger(p.version)||p.version<1||
     typeof p.title!=='string'||!p.title.trim()||p.title.length>48||
     !['private','none'].includes(p.database)||typeof p.window!=='boolean'||typeof p.network!=='boolean'||
     !Number.isSafeInteger(p.resources?.ram)||p.resources.ram<64||
     !Number.isSafeInteger(p.resources.caps)||p.resources.caps<1024||
     !Array.isArray(p.imports)||!p.imports.every(n=>typeof n==='string'&&n.split('.').length===2&&n.split('.').every(validName))||
     !p.exports||Array.isArray(p.exports)||typeof p.exports!=='object'||
     !Object.entries(p.exports).every(([name,s])=>validName(name)&&types.includes(s?.args)&&types.includes(s?.result))||
     !['service','view','css','html','schema'].every(k=>typeof p[k]==='string'))throw Error('manifest')
  if(p.window)new Function('React',p.view)
  new Function(p.service)
}
function permissions(p){
  return JSON.stringify([p.id,p.database,p.schema,p.resources,p.network,p.window,p.imports,p.exports])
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
        route('Gui')
        route('Report | label: call','child '+p.id)
      }else{
        route('ROM | label: role','parent | label: '+(p.network?'web':'worker')+'.role')
        route('Report | label: control')
        if(p.database==='private'||p.id==='files')route('Report | label: call')
        if(p.network)route('Nic')
      }
      for(const name of services.slice(0,7))route(name)
    }
    component(false,p.resources.ram,p.resources.caps)
    if(p.window)component(true,768,2048)
  }
  // Parent budget 5 GiB / 20,480 caps. Reserve one service budget for init.
  if(ram>5120-64||caps>20480-1024||nics>1)throw Error('fleet capacity')
  return out.concat('-','').join('\n')
}

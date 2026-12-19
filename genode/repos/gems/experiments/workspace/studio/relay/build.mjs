// Run from workspace with the path to slop-computer and an output directory.
import {build} from 'esbuild'
import {readFile,writeFile,mkdir,copyFile} from 'node:fs/promises'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
const [root,out,test]=process.argv.slice(2)
const here=fileURLToPath(new URL('.',import.meta.url))
const source=join(resolve(root),'apps','relay')
const read=(dir,file)=>readFile(join(dir,file),'utf8')
const local=file=>read(here,file)
const text=file=>read(source,file)
const script=code=>'<script>'+code.replace(/<\/script/gi,'<\\/script')+'\n</script>'
const patch=(body,from,to)=>{
  if(!body.includes(from))throw Error('Relay integration point changed: '+from)
  return body.replace(from,()=>to)
}
async function inline(html){
  const tags=html.matchAll(/<script\s+(type="module"\s+)?src="([^"]+)"><\/script>/g)
  for(const [tag,module,name] of tags){
    let body
    if(module){
      const result=await build({entryPoints:[join(source,name)],bundle:true,write:false,
        format:'iife',target:'chrome122',loader:{'.png':'dataurl','.svg':'dataurl'}})
      body=result.outputFiles[0].text
    }else body=await text(name)
    if(name==='js/store.js'){
      body=body.replaceAll("'/_blob/' + im.asset",'window.relayStore.assets.url(im.asset)')
      body=patch(body,`const r = await fetch(src);
  if (!r.ok) throw new Error('could not load image ' + im.id + ' (' + r.status + ')');
  return r.blob();`, 'return src;')
      body=patch(body,`const blob = await (await fetch(im.src)).blob();
        const up = await this.assets.upload(blob, { type: blob.type || 'image/png' });`,
        'const up=await this.assets.uploadURL(im.src), blob={type:up.contentType};')
    }
    if(name==='js/boot.js'){
      body=patch(body,"'/_blob/' + o.asset",'window.relayStore.assets.url(o.asset)')
      body=patch(body,'boot();','boot().then(()=>genode.log("Relay ready"))')
    }
    html=patch(html,tag,script(body))
  }
  return html
}
await mkdir(out,{recursive:true})
const code=await Promise.all(['core','ui','chat','views','images','standins','viewer'].map(n=>text('js/'+n+'.js')))
const viewer='<script type="application/json" id="relay-viewer">'+JSON.stringify(code).replaceAll('<','\\u003c')+'</script>'
const capabilities=await Promise.all(['channel.js','store.js','agent.js'].map(local))
const binding='window.claude={use:async name=>({...window.relayStore,agent:window.relayAgent,downloads:window.relayDownloads})[name]??null}'
// This Blink build lacks CSS light-dark(). Use the upstream light values.
const css=(await text('style.css')).replace(/light-dark\((#[0-9a-f]+|rgb\([^)]+\)),(?:#[0-9a-f]+|rgb\([^)]+\))\)/gi,'$1')
if(css.includes('light-dark('))throw Error('unresolved Relay palette')
let html=patch(await text('index.html'),'<link rel="stylesheet" href="style.css">','<style>'+css+'</style>')
html=patch(html,'<script src="js/boot.js"></script>',viewer+script(await text('vendor/jspdf.umd.min.js'))+
  script(await local('compute.js'))+script(await local('system.js'))+script(binding)+'<script src="js/boot.js"></script>')
html=patch(html,'<script src="js/core.js"></script>',capabilities.map(script).join('\n')+'<script src="js/core.js"></script>')
html=await inline(html)
if(test)html=html.slice(0,html.lastIndexOf('</body>'))+script(await readFile(test,'utf8'))+'</body></html>'
const digest=createHash('sha256').update(html).digest('hex')
html=patch(html,'<body>','<body>'+script('genode.log("Relay document '+digest+'")'))
await writeFile(join(out,'relay.html'),html)
await copyFile(join(here,'preview.html'),join(out,'relay_preview.html'))
console.log('Relay',Buffer.byteLength(html),'bytes · payload SHA-256',digest)

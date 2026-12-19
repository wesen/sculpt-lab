// Run from experiments/workspace. The shared renderer stays in ROM.
import {build} from 'esbuild'
import {readFile,writeFile,mkdir} from 'node:fs/promises'
import {join} from 'node:path'
const read=path=>readFile(path,'utf8')
const dir=process.argv[2]||'studio/apps/tasks'
const file=name=>read(join(dir,name))
const meta=JSON.parse(await file('manifest.json'))
if(!/^[a-z][a-z0-9_]{0,31}$/.test(meta.id)||!['private','none'].includes(meta.database)||
   !Number.isSafeInteger(meta.version)||meta.version<1||typeof meta.title!=='string'||!meta.title.trim())
  throw Error('invalid application manifest')
async function compile(name){
  const result=await build({entryPoints:[join(dir,name)],bundle:true,write:false,format:'iife',
    globalName:'StudioModule',minify:true,jsx:'transform',tsconfigRaw:{compilerOptions:{jsx:'react'}},target:'chrome122'})
  return result.outputFiles[0].text+'\nreturn StudioModule.default'
}
const document=meta.document===true
if(document&&(!meta.window||!['relay','desktop_notes'].includes(meta.id)))throw Error('no such ROM document')
const embedded=meta.window!==false&&!document
const pkg={...meta,service:await compile('service.ts'),view:!embedded?'':await compile('view.tsx'),
  html:!embedded?'':await file('header.html'),css:!embedded?'':await file('style.css'),
  schema:meta.database==='none'?'':await file('schema.sql')}
for(const code of (!embedded?[pkg.service]:[pkg.service,pkg.view]))if(typeof new Function('React',code)()!=='function')
  throw Error('the module needs a default function')
const json=JSON.stringify(pkg)
// Reserve room for the largest serialized catalog envelope on the 64 KiB session.
if(Buffer.byteLength(JSON.stringify({args:JSON.stringify({pkg})}))+2048>65536)
  throw Error('package exceeds the Report channel')
await mkdir('dist/studio',{recursive:true})
const output=process.argv[3]||'dist/studio/package.json'
await writeFile(output,json)
console.log(pkg.id,pkg.version,Buffer.byteLength(json),'package bytes')
if(process.argv[3])process.exit(0)
const runtime=await read('../services/js/runtime.js')
for(const [target,name] of [['app','supervisor'],['http','gateway']]){
  const program=await read('studio/'+name+'.js')
  const source=runtime.replace('/* application */',()=>program.replace('/* initial */',()=>json))
  new Function(source)
  await writeFile('dist/studio/'+target+'.js',source)
}
const renderer=await build({entryPoints:['studio/client.tsx'],bundle:true,write:false,
  minify:true,target:'chrome122',define:{'process.env.NODE_ENV':'"production"'}})
const html='<!doctype html><meta charset="utf-8"><title>Studio</title><style>'+
  await read('studio/shell.css')+'</style><div id="studio"></div><script>'+
  renderer.outputFiles[0].text.replaceAll('</script','<\\/script')+'</script>'
await writeFile('dist/studio/index.html',html)
console.log(Buffer.byteLength(html),'document bytes')

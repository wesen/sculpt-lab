import {build} from 'esbuild'
import {readFile,mkdir,writeFile} from 'node:fs/promises'
const protocol=await readFile('../js_services/raw/protocol.js','utf8')
await mkdir('dist/notes',{recursive:true})
async function bundle(entry) {
  const result=await build({entryPoints:['notes/'+entry],format:'iife',bundle:true,
    globalName:'notes',minify:true,write:false,charset:'utf8',target:'chrome122',
    define:{'process.env.NODE_ENV':'"production"'},banner:{js:protocol}})
  return result.outputFiles[0].text
}
for (const target of ['service','fault','probe'])
  await writeFile('dist/notes/'+target+'.js',await bundle(target+'.ts')+'\nnotes.default\n')
if(process.argv.includes('--view')) {
  const code=(await bundle('view.tsx')).replace(/<\/script/gi,'<\\/script')
  const css=await readFile('notes/view.css','utf8')
  await writeFile('dist/notes/index.html',`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Notes</title>
<style>${css}</style></head><body><div id="notes"></div>
<script>${code}</script></body></html>`)
}

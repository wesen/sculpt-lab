// A local Blink document has no network loader. Deliver the whole trusted
// application as one ROM, with the stylesheet and script inline.
import { build } from 'esbuild'
import { writeFile, mkdir } from 'node:fs/promises'

const options = {
  bundle: true, target: 'chrome122', minify: true, write: false,
  legalComments: 'inline', charset: 'utf8',
}
const [js, css] = await Promise.all([
  build({...options, entryPoints: ['main.tsx'], format: 'iife',
    define: {'process.env.NODE_ENV': '"production"'}}),
  build({...options, entryPoints: ['workspace.css']}),
])
const code = js.outputFiles[0].text.replace(/<\/script/gi, '<\\/script')
const html = `<!doctype html>
<html lang=en><head>
<meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>${process.argv[2] || 'Folio'}</title>
<style>${css.outputFiles[0].text}</style>
</head>
<body><div id="folio"></div><script>${code}</script></body></html>`
await mkdir('dist', {recursive:true})
await writeFile('dist/index.html',html)
console.log('Folio document', Buffer.byteLength(html),'bytes')

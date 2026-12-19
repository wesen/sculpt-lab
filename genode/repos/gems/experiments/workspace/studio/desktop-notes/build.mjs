// node studio/desktop-notes/build.mjs <slop-computer> <output directory>
import {readFile,writeFile,mkdir,readdir,copyFile} from 'node:fs/promises'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
const [root,output] = process.argv.slice(2)
const here = fileURLToPath(new URL('.',import.meta.url))
const source = join(resolve(root),'apps/examples/desktop-notes')
const out = resolve(output)
const local = name => readFile(join(here,name),'utf8')
const upstream = name => readFile(join(source,name),'utf8')
const config = JSON.parse(await upstream('app.json'))
const actor = await upstream(config.actor)
const templates = {}
for (const name of (await readdir(join(source,'templates'))).sort()) {
  if (name.endsWith('.md')) templates[name.slice(0,-3)] = await upstream('templates/'+name)
}

// Use Studio's standard bundler and Report size checks on the actual actor source.
const input = join(out,'desktop-notes')
await mkdir(input,{recursive:true})
await copyFile(join(here,'manifest.json'),join(input,'manifest.json'))
// Immutable file revisions share the Relay SQL implementation, in Notes' own database.
const fileSchema = await local('../relay/schema.sql')
const marker = fileSchema.indexOf('CREATE TABLE IF NOT EXISTS relay_stage')
if (marker === -1) throw Error('missing file schema')
await writeFile(join(input,'schema.sql'),await local('schema.sql')+'\n'+fileSchema.slice(marker))
await writeFile(join(input,'service.ts'),
  'import {createService} from '+JSON.stringify(join(here,'service.ts'))+
  '\nexport default createService(function(use, defineActor){\n'+actor+'\n})')
execFileSync(process.execPath,[join(here,'../build.mjs'),input,join(out,'desktop_notes.json')],
  {stdio:'inherit',cwd:join(here,'../..')})

let html = await upstream(config.page)
function patch(from,to) {
  const next = html.replace(from,()=>to)
  if (next===html) throw Error('Notes integration point changed: '+from)
  html = next
}
const script = text => '<script>'+text.replace(/<\/script/gi,'<\\/script')+'\n</script>'
patch('</style>',await local('style.css')+'\n</style>')
patch('<form id="add">',await local('actions.html')+'\n  <form id="add">')
patch(/<span class="hint" id="keys">.*?<\/span>/,
  '<span class="hint" id="keys"><kbd>Ctrl</kbd> <kbd>Enter</kbd> to add · Ctrl+Shift+N in Atlas</span>')
patch('Drop text on the tray icon, or press ⌘⇧Y anywhere.', 'Drop text here, or choose Quick note in Atlas.')
patch('const route = () => location.hash.replace(/^#/, \'\') || \'/\';', 'const route = window.notesPage.route;')
patch("addEventListener('hashchange', show)", "addEventListener('notesroute', show)")
patch(/const slop = await claude.use[\s\S]*?const render = /,
  "const slop = window.notesPage;\n  $('desk').hidden = false;\n  $('status').textContent = 'On Atlas';\n  const render = ")
patch("if (desk && desk.features.includes('windows')) {",'{')
patch("$('total').textContent = notes.length;", "$('total').textContent = notes.length;\n    $('total').nextSibling.textContent = notes.length===1 ? ' note' : ' notes';")
patch('Pop out ↗','Open')
patch(/b.onclick = \(\) => desk.live.*?;/,"b.onclick = () => slop.navigate('/note/' + n.id);")
patch("if (db) {\n    db.collection('notes').onSnapshot(", '{\n    slop.subscribe(')
patch(/    }, \(e\) => \{\s+\$\('error'\)[\s\S]*?    }\);/, '    });')
patch(/    \/\/ While saving,[\s\S]*?\$\('desk'\).classList.add/, "    $('desk').classList.add")
patch(/      await lease\?\.tray.*?;/, '')
patch(/      await lease\?\.release\(\);/, '')
let files = await local('../relay/store.js')
files = files.replace("window.relayCall('store', r)","window.relayCall('notes', {op:'file',payload:r})")
  .replace("window.relayStore = {db, user, files, assets}","window.notesFiles = files")
if (!files.includes('window.notesFiles') || !files.includes("op:'file'")) throw Error('missing private file binding')
patch('</main>', '</main>\n'+script(await local('../relay/channel.js'))+script(files)+
  script('window.notesTemplates='+JSON.stringify(templates))+script(await local('page.js')))
await writeFile(join(out,'notes.html'),html)
console.log('Desktop Notes', Buffer.byteLength(html), 'document bytes')

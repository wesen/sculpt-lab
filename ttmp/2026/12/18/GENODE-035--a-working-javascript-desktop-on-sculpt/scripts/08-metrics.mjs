// Node 24 loads the same TypeScript parser used in the actual view.
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
const {children}=await import(resolve('repos/gems/experiments/workspace/studio/apps/monitor/report.ts'))
for(const file of process.argv.slice(2)){
  const text=readFileSync(file,'utf8')
  const rows=children(text)
  assert.equal(rows.length,text.match(/^\+ child /gm).length)
  assert.equal(new Set(rows.map(r=>r.id)).size,rows.length)
  const mib=rows.reduce((total,r)=>total+r.mib,0)
  const caps=rows.reduce((total,r)=>total+r.caps,0)
  console.log(file.split('/').pop(),rows.length,'children',mib.toFixed(2),'MiB',caps,'used caps')
  if(rows.length===5){assert.equal(mib,380.5859375);assert.equal(caps,519)}
  else assert.equal(rows.length,12)
}

// From Genode source after node notes/build.mjs in the workspace.
import {readFile} from 'node:fs/promises'
import assert from 'node:assert/strict'
const program=await readFile('repos/gems/experiments/workspace/dist/notes/service.js','utf8')
const generation='a'.repeat(32), boot='b'.repeat(32)
const bytes=text=>Buffer.byteLength(text)+1
function trySave(body) {
  const receive=(0,eval)(program)
  receive('boot',boot)
  receive('restore','')
  receive('request',JSON.stringify({action:'attach',boot,generation}))
  const cmd=JSON.stringify({action:'save',boot,generation,seq:1,baseRevision:0,body})
  const reply=receive('request',cmd)
  return {command:bytes(cmd),channel:reply?.[0],reply:reply?.[1]}
}
console.log('sample,count,command_bytes_with_nul,committed_bytes_with_nul,next_result')
for(const [name,char] of [['ascii','a'],['cjk','界'],['astral','🌿'],['linefeed','\n']]) {
  let lo=0,hi=4096
  while(lo+1<hi) {
    const n=Math.floor((lo+hi)/2)
    if(trySave(char.repeat(n)).channel==='commit') lo=n
    else hi=n
  }
  const last=trySave(char.repeat(lo)), next=trySave(char.repeat(hi))
  assert.equal(last.channel,'commit')
  assert.equal(JSON.parse(next.reply).rejection.error,'full')
  console.log([name,lo,last.command,bytes(last.reply),'full'].join(','))
}

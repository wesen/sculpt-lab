import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import assert from 'node:assert/strict'
export function records(binary, directory, label) {
  const child = spawn(binary, [directory + '/notes.db', label], {stdio:['pipe','pipe','inherit']})
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]()
  let largest = 0
  async function query(sql, values={}, init=false) {
    const request = JSON.stringify({op:'sdk',sql,args:JSON.stringify(values),init})
    largest = Math.max(largest,Buffer.byteLength(request))
    assert(largest < 65536)
    child.stdin.write(request + '\n')
    const {value, done} = await lines.next()
    assert.equal(done, false)
    const r = JSON.parse(value)
    if (r.error) throw Error(r.error)
    return r.value
  }
  return {query, close() {child.stdin.end()}, largest() {return largest}}
}

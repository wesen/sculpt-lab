// From the source checkout: node <ticket>/scripts/measure.mjs prior.txt current.txt serial.txt
// Use one uninterrupted startup per process. Keep the serial segment ending before any restart.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
const {children} = await import(pathToFileURL(resolve('repos/gems/experiments/workspace/studio/apps/monitor/report.ts')))
const [prior, current, serial] = process.argv.slice(2).map(path => readFileSync(path,'utf8'))
const windows = text => children(text).filter(x => x.name.endsWith('_ui'))
const before = windows(prior), after = windows(current)
const rowBytes = 800 * 4, height = 768
const sum = (rows, key) => rows.reduce((total, r) => total + r[key], 0)
const frames = new Map()
for (const line of serial.split('\n')) {
  const entry = /-> ([\w-]+_ui)\] (PRESENT |PA backing_kib=)/.exec(line)
  if (!entry) continue
  const name = entry[1]
  const values = Object.fromEntries(Array.from(line.matchAll(/\b(\w+)=(\d+)/g), m => [m[1], Number(m[2])]))
  if (!frames.has(name)) frames.set(name, [])
  const list = frames.get(name)
  if (entry[2] === 'PRESENT ') {
    const {frame, rows, first, past, raster_us, publish_us} = values
    assert.equal(frame, list.length + 1, name + ' missing frame or process restart')
    assert(frame <= 12 && first <= past && past <= height && rows <= past - first)
    if (!rows) assert.equal(first + past, 0)
    if (frame === 1) assert.equal(rows, height)
    assert(raster_us >= 0 && publish_us >= 0)
    list.push({...values, write: rows * rowBytes, refresh: (past - first) * rowBytes})
  } else {
    const last = list.at(-1)
    assert(last && (last.frame === 1 || last.frame === 12) && !last.pool)
    assert.equal(values.backing_kib, values.chunks * 512)
    assert.equal(values.whole_kib, values.supers * 2048)
    assert(values.chunks >= values.supers && values.chunks <= 4 * values.supers)
    last.pool = values
  }
}
assert.equal(before.length, 5)
assert.deepEqual([...frames.keys()].sort(), after.map(x => x.name).sort())
for (const [name, list] of frames) {
  assert.equal(list.length, 12, name + ' missing samples')
  assert(list[0].pool && list[11].pool, name + ' missing pool snapshot')
}
const selected = before.map(({name}) => {
  const found = after.filter(x => x.name === name)
  assert.equal(found.length, 1, 'Expected one current row for ' + name)
  return found[0]
})
console.log('name old_MiB new_MiB old_caps new_caps backing_KiB whole_KiB')
for (const count of [...before, {name:'sum', mib:sum(before,'mib'), caps:sum(before,'caps')}]) {
  const {name, mib, caps} = count
  const same = selected.filter(row => name === 'sum' || row.name === name)
  const pools = same.map(x => frames.get(x.name)[0].pool)
  console.log(name, mib, sum(same,'mib'), caps, sum(same,'caps'), sum(pools,'backing_kib'), sum(pools,'whole_kib'))
}
for (const {name,mib,caps} of after.filter(x => !before.some(y => x.name === y.name)))
  console.log('extra',name,'MiB',mib,'caps',caps)
function report(name, list) {
  console.log(name, list.length, list.filter(x => x.rows === 0).length, list.length * rowBytes * height,
    sum(list, 'write'), sum(list, 'refresh'), sum(list, 'raster_us'), sum(list, 'publish_us'))
}
console.log('name frames skipped full_bytes copied_bytes refresh_coverage_bytes raster_us publish_us')
for (const [name, list] of frames) report(name, list)
const common = before.flatMap(({name}) => frames.get(name))
report('five', common)
report('five_after_first', common.filter(x => x.frame > 1))
report('all', [...frames.values()].flat())

const all = [...frames.values()].flat()
function timing(name, rows) {
  if (!rows.length) return
  const limits = key => {
    const values = rows.map(row => row[key]).sort((a,b) => a-b)
    const middle = Math.floor(values.length/2)
    const median = values.length % 2 ? values[middle] : (values[middle-1]+values[middle])/2
    return [values[0], median, values.at(-1)]
  }
  console.log(name,rows.length,...limits('raster_us'),...limits('publish_us'))
}
console.log('group count raster_min_us raster_median_us raster_max_us publish_min_us publish_median_us publish_max_us')
timing('all',all)
timing('unchanged',all.filter(r => r.rows === 0))
timing('changed_after_first',all.filter(r => r.frame > 1 && r.rows > 0))
timing('first',all.filter(r => r.frame === 1))
for (const group of [after, children(current)])
  console.log('current children', group.length, 'MiB', sum(group,'mib'), 'caps', sum(group,'caps'))

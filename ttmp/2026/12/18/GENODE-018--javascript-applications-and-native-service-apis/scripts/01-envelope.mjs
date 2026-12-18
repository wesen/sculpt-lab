// Exercise the checked-in protocol on both sides of its UTF-8 boundary.
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { strict as assert } from 'node:assert'
const source = new URL('../../../../../../genode/repos/gems/experiments/js_services/raw/protocol.js', import.meta.url)
const protocol = runInNewContext(readFileSync(source, 'utf8') + '\nprotocol')
console.log('sample,utf16_units,utf8_bytes_with_nul,fits')
for (const [sample, codepoint] of [['ascii', 'a'], ['accent', 'é'], ['astral', '📝']]) {
  const message = body => JSON.stringify({generation:'view1',seq:1,action:'save',body})
  const room = 4096 - 1 - Buffer.byteLength(message(''))
  const edge = codepoint.repeat(Math.floor(room / Buffer.byteLength(codepoint)))
  for (const text of [message(edge), message(edge + codepoint)]) {
    const bytes = Buffer.byteLength(text) + 1
    assert.equal(protocol.fits(text), bytes <= 4096)
    console.log([sample, text.length, bytes, protocol.fits(text)].join(','))
  }
}

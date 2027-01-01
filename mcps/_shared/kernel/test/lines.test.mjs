import { test } from 'node:test'
import assert from 'node:assert/strict'
import { PassThrough } from 'node:stream'
import { onLines } from '../lines.mjs'

const read = (chunks) => new Promise((resolve) => {
  const s = new PassThrough()
  const lines = []
  onLines(s, (l) => lines.push(l), () => resolve(lines))
  for (const c of chunks) s.write(c)
  s.end()
})

test('U+2028 and U+2029 inside a message do not split it', async () => {
  const message = { text: 'one\u2028two\u2029three\u0085four' }
  const lines = await read([JSON.stringify(message) + '\n'])
  assert.equal(lines.length, 1)
  assert.deepEqual(JSON.parse(lines[0]), message)
})

test('messages cut anywhere, even inside a character, come back whole and in order', async () => {
  const sent = [{ a: 'é🦖\u2028' }, { b: 'x'.repeat(5000) }, { c: 1 }]
  const bytes = Buffer.from(sent.map((m) => JSON.stringify(m) + '\n').join(''))
  for (const size of [1, 2, 3, 7, 4096]) {
    const chunks = []
    for (let i = 0; i < bytes.length; i += size) chunks.push(bytes.subarray(i, i + size))
    assert.deepEqual((await read(chunks)).map((l) => JSON.parse(l)), sent)
  }
})

test('CRLF, blank lines and a last line without a newline', async () => {
  assert.deepEqual(await read(['a\r\n\nb']), ['a', '', 'b'])
})

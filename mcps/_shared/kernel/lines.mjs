// Newline-delimited JSON over a stream: one callback per line, split on "\n"
// only. node:readline also splits on U+2028 and U+2029, which JSON allows
// unescaped inside strings, so one such character in a tool description or a
// result cut the message in two and the call hung until it timed out.

import { StringDecoder } from 'node:string_decoder'

export function onLines(stream, onLine, onEnd) {
  const decoder = new StringDecoder('utf8')
  let parts = []
  const emit = (last) => {
    const line = parts.length ? parts.join('') + last : last
    parts = []
    onLine(line.endsWith('\r') ? line.slice(0, -1) : line)
  }
  const take = (text) => {
    let from = 0
    for (let at; (at = text.indexOf('\n', from)) >= 0; from = at + 1) emit(text.slice(from, at))
    if (from < text.length) parts.push(text.slice(from))
  }
  stream.on('data', (chunk) => take(typeof chunk === 'string' ? chunk : decoder.write(chunk)))
  stream.on('end', () => {
    take(decoder.end())
    if (parts.length) emit('')
    onEnd?.()
  })
}

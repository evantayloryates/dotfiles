// A server with a large tool list, for gateway tests: more than 64 KB (one
// pipe's worth) and with U+2028 and U+2029 in descriptions and results, which
// JSON carries unescaped. Runpod's server has both.
import { serveMcp } from '../../_shared/kernel/mcp-stdio.mjs'
const filler = `first line\u2028second line\u2029${'words '.repeat(160)}`
const tools = Array.from({ length: 120 }, (_, i) => ({
  name: `tool-${i}`,
  description: `Tool ${i}. ${filler}`,
  inputSchema: { type: 'object', properties: { text: { type: 'string' } } },
  annotations: { readOnlyHint: true },
  handler: ({ text = '' }) => `${i}:${text}:${'\u2028x'.repeat(50_000)}`,
}))
await serveMcp({ name: 'fake-large', version: '1', tools })

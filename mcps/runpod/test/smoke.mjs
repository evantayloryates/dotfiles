// Live, read-only smoke test: starts the service the way anchor does and
// checks that the saved key works. Creates nothing and prints no secrets.
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { connectStdio } from '../../anchor/src/mcp-client.mjs'

const run = join(dirname(fileURLToPath(import.meta.url)), '../../_shared/bin/run')
const client = await connectStdio([run, 'runpod'], { startTimeoutMs: 20_000 })
let failed = 0
const check = (name, ok, detail) => { if (!ok) failed++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail ? `: ${detail}` : ''}`) }

const tools = await client.listTools()
check('lists its tools', tools.length > 100, `${tools.length} tools`)
for (const [name, args] of [['get-balance', {}], ['list-pods', {}], ['list-endpoints', {}], ['list-gpu-types', {}]]) {
  const r = await client.callTool(name, args)
  const text = (r.content || []).map((c) => c.text || '').join('')
  check(name, !r.isError && text.length > 1, r.isError ? text.slice(0, 200) : `${text.length} characters`)
}
client.close()
process.exit(failed ? 1 : 0)

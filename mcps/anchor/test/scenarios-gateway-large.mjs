// A gateway whose server lists many tools and uses U+2028/U+2029: it must
// release, and calls must carry those characters and large results intact.
// Uses its own services folder and state, so it leaves no fixtures behind.
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFileSync, execSync } from 'node:child_process'

const ROOT = mkdtempSync(join(tmpdir(), 'anchor-large-'))
process.env.ANCHOR_STATE_DIR = join(ROOT, 'state')
process.env.ANCHOR_SERVICES_DIR = join(ROOT, 'services')
await import('./env.mjs')
const { startHarness } = await import('./client.mjs')
const { connectStdio } = await import('../src/mcp-client.mjs')
const HERE = dirname(fileURLToPath(import.meta.url))
const results = []
const check = (name, ok, detail = '') => results.push({ name, ok: !!ok, detail: ok ? '' : String(detail).slice(0, 400) })

const command = [process.execPath, join(HERE, 'fake-large-server.mjs')]
const client = await connectStdio(command, { startTimeoutMs: 5000 })
const tools = await client.listTools().catch((e) => e)
client.close()
check('a tool list with U+2028 in it arrives whole', Array.isArray(tools) && tools.length === 120 && tools[0].description.includes('\u2028'), tools.message)

const dir = join(process.env.ANCHOR_SERVICES_DIR, 'large')
mkdirSync(dir, { recursive: true }); mkdirSync(process.env.ANCHOR_STATE_DIR, { recursive: true })
const operations = Object.fromEntries(Array.from({ length: 120 }, (_, i) => [`tool_${i}`, { tool: `tool-${i}`, description: `Tool ${i}.`, class: 'read' }]))
writeFileSync(join(dir, 'service.json'), JSON.stringify({ description: 'large gateway', version: '2026-10-19.001', operations }))
writeFileSync(join(dir, 'gateway.json'), JSON.stringify({ command, startTimeoutMs: 10_000 }))
writeFileSync(join(dir, 'GUIDE.md'), '# large\n')
const release = (cmd) => { try { return JSON.parse(execFileSync(process.execPath, [join(HERE, '../src/release.mjs'), cmd, 'large']).toString()) } catch (e) { return { ok: false, error: String(e.stdout || e) } } }
const rel = release('release')
check('a report of more than 64 KB passes the release check', rel.ok, JSON.stringify(rel))
release('promote')

const h = await startHarness({ name: 'gateway-large' })
const text = 'sent\u2028and\u2029back 🦖'
const r = (await h.call('anchor_run', { calls: [{ target: 'large:tool_7', args: { text } }] })).data?.[0]
check('arguments and a large result keep U+2028 and U+2029', r?.ok && r.value === `7:${text}:${'\u2028x'.repeat(50_000)}`, JSON.stringify(r)?.slice(0, 300))
await h.close()
try { execSync(`pkill -9 -f "daemon.mjs --state ${process.env.ANCHOR_STATE_DIR}"`) } catch {}
rmSync(ROOT, { recursive: true, force: true })

for (const x of results) console.log(`${x.ok ? 'PASS' : 'FAIL'}  ${x.name}${x.detail ? `\n      ${x.detail}` : ''}`)
console.log(`\n${results.filter((x) => x.ok).length}/${results.length} passed`)
process.exit(results.every((x) => x.ok) ? 0 : 1)

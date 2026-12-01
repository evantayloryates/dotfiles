#!/usr/bin/env node
// kickoff-replay: a zero-dependency MCP stdio server that turns a PostHog
// session recording (raw rrweb events) into a readable interaction timeline:
// navigation, clicks with the label of what was clicked, inputs, dialogs
// opening and closing, watched text appearing, console lines and network
// calls. The harness model reads the timeline; no third-party AI sees the
// recording (PostHog Replay Vision would send it to Gemini).
//
// Harness-only. Recordings hold client PHI (page text is recorded as shown),
// so nothing else may be pointed at this script. Read-only: it calls two GET
// routes with the harness's read-scoped PostHog key. See ../../README.md.
//
// Transport: MCP stdio (spec 2025-06-18) — newline-delimited JSON-RPC 2.0.

import { createInterface } from 'node:readline'

const TOKEN = process.env.KICKOFF_POSTHOG_TOKEN
const PROJECT = '433067' // Kickoff Production, the only project the key reaches
const API = `https://us.posthog.com/api/environments/${PROJECT}/session_recordings`
const SUPPORTED_PROTOCOLS = ['2025-06-18', '2025-03-26', '2024-11-05']

const DEFAULT_MAX_EVENTS = 400
const HARD_MAX_EVENTS = 1500
const MAX_BLOBS = 120
const LABEL_CHARS = 80
const TEXT_CHARS = 160

const log = (...args) => console.error('[kickoff-replay]', ...args)
class ToolError extends Error {}

// ---------------------------------------------------------------------------
// PostHog

async function get(url, { text = false } = {}) {
  if (!TOKEN) throw new ToolError('No PostHog token: KICKOFF_POSTHOG_TOKEN is not set for this server (zdr-harness reload-auth)')
  for (let attempt = 0; attempt < 6; attempt++) {
    let res
    try {
      res = await fetch(url, { headers: { authorization: `Bearer ${TOKEN}` } })
    } catch (err) {
      throw new ToolError(`PostHog is not reachable (${err.cause?.code || err.message})`)
    }
    if (res.status >= 500 && attempt < 3) {
      await new Promise((r) => setTimeout(r, 2000 * (attempt + 1)))
      continue
    }
    if (res.status === 429) {
      // A burst limit answers with a retry-after of a few seconds: wait it out.
      // Only a long one (the hourly snapshot quota) goes back to the caller.
      const retryAfter = Number(res.headers.get('retry-after') || 0)
      if (retryAfter > 0 && retryAfter <= 60 && attempt < 5) {
        log(`rate limited; waiting ${retryAfter + 1}s`)
        await new Promise((r) => setTimeout(r, (retryAfter + 1) * 1000))
        continue
      }
      const body = (await res.text().catch(() => '')).slice(0, 200)
      throw new ToolError(`PostHog rate limit on recordings (retry-after ${res.headers.get('retry-after') || '?'} s): ${body}. Wait, then read a narrower window.`)
    }
    if (!res.ok) {
      const body = (await res.text().catch(() => '')).slice(0, 300)
      throw new ToolError(`PostHog GET failed: HTTP ${res.status} ${body}`)
    }
    return text ? res.text() : res.json()
  }
  throw new ToolError('PostHog: still failing after retries')
}

const SESSION_ID = /^[0-9a-zA-Z-]{8,128}$/

async function sources(sessionId) {
  const data = await get(`${API}/${encodeURIComponent(sessionId)}/snapshots?blob_v2=true`)
  return (data.sources || []).filter((s) => s.source === 'blob_v2')
}

// One request per range of chunks: PostHog rate-limits the snapshot route per
// key, and a long call has dozens of chunks.
const BATCH = 15
async function blobRange(sessionId, startKey, endKey) {
  const raw = await get(
    `${API}/${encodeURIComponent(sessionId)}/snapshots?source=blob_v2&start_blob_key=${startKey}&end_blob_key=${endKey}`,
    { text: true }
  )
  const out = []
  for (const line of raw.split('\n')) {
    if (!line.trim()) continue
    try {
      const parsed = JSON.parse(line)
      const ev = Array.isArray(parsed) ? parsed[1] : parsed
      if (ev && typeof ev === 'object') out.push(ev)
    } catch {
      /* skip a torn line */
    }
  }
  return out.sort((a, b) => a.timestamp - b.timestamp)
}

// ---------------------------------------------------------------------------
// rrweb DOM mirror: just enough to name what was clicked or appeared

const NODE = { Document: 0, DocumentType: 1, Element: 2, Text: 3, CDATA: 4, Comment: 5 }

class Mirror {
  constructor() {
    this.nodes = new Map()
  }
  reset() {
    this.nodes.clear()
  }
  add(node, parentId) {
    if (!node || node.id === undefined) return
    const entry = {
      id: node.id,
      type: node.type,
      tag: node.tagName ? String(node.tagName).toLowerCase() : null,
      attrs: node.attributes || {},
      text: node.type === NODE.Text ? String(node.textContent || '') : '',
      parent: parentId,
      children: [],
    }
    const old = this.nodes.get(node.id)
    if (old && old.parent !== undefined) this.detach(old)
    this.nodes.set(node.id, entry)
    if (parentId !== undefined && this.nodes.has(parentId)) this.nodes.get(parentId).children.push(node.id)
    for (const child of node.childNodes || []) this.add(child, node.id)
  }
  detach(entry) {
    const p = this.nodes.get(entry.parent)
    if (p) p.children = p.children.filter((c) => c !== entry.id)
  }
  remove(id) {
    const entry = this.nodes.get(id)
    if (!entry) return
    this.detach(entry)
    const stack = [id]
    while (stack.length) {
      const cur = this.nodes.get(stack.pop())
      if (!cur) continue
      stack.push(...cur.children)
      this.nodes.delete(cur.id)
    }
  }
  text(id, limit = LABEL_CHARS) {
    let out = ''
    const walk = (nid, depth) => {
      if (out.length >= limit || depth > 12) return
      const n = this.nodes.get(nid)
      if (!n) return
      if (n.type === NODE.Text) out += ` ${n.text}`
      else if (n.tag !== 'script' && n.tag !== 'style' && n.tag !== 'svg') for (const c of n.children) walk(c, depth + 1)
    }
    walk(id, 0)
    return clip(out.replace(/\s+/g, ' ').trim(), limit)
  }
  ancestors(id, max = 25) {
    const out = []
    let cur = this.nodes.get(id)
    while (cur && out.length < max) {
      out.push(cur)
      cur = this.nodes.get(cur.parent)
    }
    return out
  }
}

const clip = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)
const INTERACTIVE = new Set(['button', 'a', 'input', 'select', 'textarea', 'label', 'option', 'summary'])
const isDialog = (n) =>
  n &&
  n.type === NODE.Element &&
  (n.attrs.role === 'dialog' ||
    n.attrs.role === 'alertdialog' ||
    n.attrs['aria-modal'] === 'true' ||
    /(^|[\s_-])(modal|dialog|drawer|popover)([\s_-]|$)/i.test(String(n.attrs.class || '')))

// A portal adds its wrapper first; the dialog itself sits a level or two down.
function findDialog(mirror, root, depth = 0) {
  if (!root || depth > 4) return null
  if (isDialog(root)) return root
  for (const c of root.children) {
    const hit = findDialog(mirror, mirror.nodes.get(c), depth + 1)
    if (hit) return hit
  }
  return null
}

function describe(mirror, id) {
  const chain = mirror.ancestors(id)
  if (!chain.length) return '(unknown element: not in the snapshot)'
  const target =
    chain.find(
      (n) =>
        n.type === NODE.Element &&
        (INTERACTIVE.has(n.tag) || ['button', 'link', 'tab', 'menuitem', 'option', 'checkbox', 'radio', 'switch'].includes(n.attrs.role))
    ) || chain.find((n) => n.type === NODE.Element) || chain[0]
  const a = target.attrs
  const label =
    a['aria-label'] || mirror.text(target.id) || a.placeholder || a.title || a.alt || a.name || a.value || ''
  const bits = [target.tag || 'node']
  if (a.type) bits.push(`type=${a.type}`)
  if (a.role) bits.push(`role=${a.role}`)
  if (a.id) bits.push(`#${clip(String(a.id), 40)}`)
  if (a['data-testid']) bits.push(`testid=${a['data-testid']}`)
  if (a.disabled !== undefined && a.disabled !== false) bits.push('disabled')
  const cls = String(a.class || '')
    .split(/\s+/)
    .filter((c) => c && !/^css-|^[a-z0-9]{6,}$/i.test(c))
    .slice(0, 3)
  if (cls.length) bits.push(`.${cls.join('.')}`)
  const dialog = chain.find(isDialog)
  const where = dialog ? ` (inside dialog "${clip(mirror.text(dialog.id, 60), 60)}")` : ''
  return `${bits.join(' ')}${label ? ` "${clip(label, LABEL_CHARS)}"` : ''}${where}`
}

// ---------------------------------------------------------------------------
// Timeline

const MOUSE = { 2: 'click', 3: 'right-click', 4: 'double-click', 5: 'focus', 6: 'blur', 9: 'tap' }

function fmtOffset(ms) {
  const s = Math.max(0, ms) / 1000
  const m = Math.floor(s / 60)
  return `${String(m).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}`
}

function parseTime(value, start) {
  if (value === undefined || value === null || value === '') return null
  if (typeof value === 'number') return start + value * 1000
  const t = Date.parse(value)
  if (Number.isNaN(t)) throw new ToolError(`Cannot read time "${value}": pass ISO-8601 UTC or seconds from the recording start`)
  return t
}

function networkLine(req) {
  let path = String(req.name || req.url || '')
  try {
    const u = new URL(path)
    path = `${u.host}${u.pathname}`
  } catch {
    /* relative */
  }
  let op = ''
  const body = req.requestBody ?? req.request?.body
  if (typeof body === 'string' && body.includes('operationName')) {
    try {
      op = JSON.parse(body).operationName || ''
    } catch {
      const m = body.match(/"operationName"\s*:\s*"([^"]+)"/)
      op = m ? m[1] : ''
    }
  }
  const status = req.responseStatus ?? req.status ?? '?'
  const dur = req.duration !== undefined ? ` ${Math.round(req.duration)}ms` : ''
  return `${req.method || 'GET'} ${clip(path, 90)}${op ? ` op=${op}` : ''} → ${status}${dur}`
}

async function timeline(args) {
  const sessionId = String(args.session_id || '')
  if (!SESSION_ID.test(sessionId)) throw new ToolError('session_id must be a PostHog session recording id')
  const maxEvents = Math.min(Math.max(Number(args.max_events) || DEFAULT_MAX_EVENTS, 20), HARD_MAX_EVENTS)
  let watch = null
  if (args.watch) {
    try {
      watch = new RegExp(String(args.watch), 'i')
    } catch {
      throw new ToolError('watch must be a valid regular expression')
    }
  }
  const kinds = new Set(
    (args.include || ['navigation', 'click', 'input', 'dialog', 'watch', 'console', 'network', 'custom']).map(String)
  )

  const all = await sources(sessionId)
  if (!all.length) throw new ToolError('No recording data for that session (not recorded, expired, or still processing)')
  const recStart = Date.parse(all[0].start_timestamp)
  const recEnd = Date.parse(all[all.length - 1].end_timestamp)
  const from = parseTime(args.from, recStart) ?? recStart
  const to = parseTime(args.to, recStart) ?? recEnd

  // Blobs before the window still matter: the DOM mirror needs the last full
  // snapshot before `from`. Fetch from the latest blob that starts with one.
  const inWindow = all.filter((s) => Date.parse(s.end_timestamp) >= from && Date.parse(s.start_timestamp) <= to)
  if (!inWindow.length) throw new ToolError(`The window has no recording data. Recording spans ${new Date(recStart).toISOString()} to ${new Date(recEnd).toISOString()}`)
  const first = all.indexOf(inWindow[0])
  const last = all.indexOf(inWindow[inWindow.length - 1])

  const mirror = new Mirror()
  const lines = []
  let dropped = 0
  let fetched = 0
  let sawFull = false
  const openDialogs = new Map()

  const push = (ts, kind, detail) => {
    if (ts < from || ts > to || !kinds.has(kind)) return
    if (lines.length >= maxEvents) {
      dropped++
      return
    }
    lines.push(`+${fmtOffset(ts - recStart)} ${new Date(ts).toISOString().slice(11, 21)}Z ${kind.padEnd(10)} ${detail}`)
  }

  const scanScreen = (ts, title) => {
    if (!watch) return
    const seen = new Set()
    for (const n of mirror.nodes.values()) {
      if (n.type !== NODE.Element || n.tag === 'script' || n.tag === 'style') continue
      const own = n.children
        .map((c) => mirror.nodes.get(c))
        .filter((c) => c && c.type === NODE.Text)
        .map((c) => c.text)
        .join(' ')
        .replace(/\s+/g, ' ')
        .trim()
      if (!own || own.length > TEXT_CHARS || !watch.test(own)) continue
      const key = `${n.tag}:${own}`
      if (seen.has(key)) continue
      seen.add(key)
      if (seen.size > 25) break
      const inDialog = mirror.ancestors(n.id).some(isDialog) ? ' (in a dialog)' : ''
      push(Math.max(ts, from), 'watch', `${title}: ${n.tag} "${clip(own, 100)}"${inDialog}`)
    }
  }

  // Walk back, a batch at a time, to a chunk holding a full snapshot (type 2)
  // at or before the window start: the DOM mirror needs it to name elements.
  const batches = []
  const fetchRange = async (a, b) => {
    fetched += b - a + 1
    if (fetched > MAX_BLOBS) throw new ToolError(`More than ${MAX_BLOBS} recording chunks; narrow from/to`)
    return blobRange(sessionId, all[a].blob_key, all[b].blob_key)
  }
  let hi = last
  let lo = Math.max(first, last - BATCH + 1)
  for (;;) {
    const evs = await fetchRange(lo, hi)
    batches.unshift(evs)
    const reachedStart = lo <= first
    if (reachedStart && (lo === 0 || evs.some((e) => e.type === 2 && e.timestamp <= from))) break
    if (lo === 0) break
    hi = lo - 1
    lo = Math.max(0, hi - BATCH + 1)
  }
  const stream = batches.flat()
  let startScanned = false
  let lastHref = null

  {
    for (const ev of stream) {
      const ts = ev.timestamp
      if (ts > to) break
      if (!startScanned && ts >= from && sawFull) {
        startScanned = true
        scanScreen(from, 'on screen at window start')
      }
      const d = ev.data || {}
      switch (ev.type) {
        case 4: {
          // rrweb writes a meta event before every full snapshot, including
          // PostHog's re-captures (tab refocused, periodic): only a changed
          // URL is a navigation. A same-URL one may or may not be a reload.
          const href = String(d.href || '')
          if (href !== lastHref) push(ts, 'navigation', `${clip(href, 140)} (${d.width}x${d.height})`)
          else push(ts, 'navigation', `re-captured, same URL (tab refocus, periodic snapshot or reload; not proof of a reload)`)
          lastHref = href
          break
        }
        case 2: // full snapshot
          mirror.reset()
          openDialogs.clear()
          mirror.add(d.node)
          sawFull = true
          if (ts >= from && startScanned) scanScreen(ts, 'on screen after re-capture')
          break
        case 3: {
          if (d.source === 0) {
            for (const r of d.removes || []) {
              for (const [dialogId, label] of openDialogs) {
                if (dialogId === r.id || mirror.ancestors(dialogId).some((n) => n.id === r.id)) {
                  push(ts, 'dialog', `closed "${label}"`)
                  openDialogs.delete(dialogId)
                }
              }
              mirror.remove(r.id)
            }
            for (const a of d.adds || []) mirror.add(a.node, a.parentId)
            for (const t of d.texts || []) {
              const n = mirror.nodes.get(t.id)
              if (n) n.text = String(t.value ?? '')
            }
            for (const at of d.attributes || []) {
              const n = mirror.nodes.get(at.id)
              if (n) for (const [k, v] of Object.entries(at.attributes || {})) v === null ? delete n.attrs[k] : (n.attrs[k] = v)
            }
            for (const a of d.adds || []) {
              const n = mirror.nodes.get(a.node?.id)
              if (!n) continue
              const dialog = findDialog(mirror, n)
              if (dialog && !openDialogs.has(dialog.id)) {
                const label = mirror.text(dialog.id, 70) || '(no text)'
                openDialogs.set(dialog.id, label)
                push(ts, 'dialog', `opened "${label}"`)
              }
              if (watch && n.type === NODE.Element) {
                const text = mirror.text(n.id, TEXT_CHARS)
                if (text && watch.test(text)) push(ts, 'watch', `appeared ${n.tag}: "${text}"`)
              }
            }
            if (watch) {
              for (const t of d.texts || []) {
                const v = String(t.value ?? '')
                if (v && watch.test(v)) push(ts, 'watch', `text changed: "${clip(v.replace(/\s+/g, ' '), TEXT_CHARS)}"`)
              }
            }
          } else if (d.source === 2 && MOUSE[d.type]) {
            if (d.type === 6) break
            push(ts, 'click', `${MOUSE[d.type]} ${describe(mirror, d.id)}`)
          } else if (d.source === 5) {
            const n = mirror.nodes.get(d.id)
            const type = String(n?.attrs?.type || n?.tag || '')
            const v = d.text === undefined ? '' : String(d.text)
            const masked = /^\*+$/.test(v)
            let shown
            if (d.isChecked !== undefined && /checkbox|radio/.test(type)) shown = `checked=${d.isChecked}`
            else if (/date|time|month|week|select|number|range/.test(type)) shown = `value="${clip(v, 40)}"${v ? '' : ' (empty)'}`
            else shown = masked ? `masked, ${v.length} chars` : `${v.length} chars`
            push(ts, 'input', `${describe(mirror, d.id)} ${shown}`)
          }
          break
        }
        case 5: {
          const tag = String(d.tag || '')
          if (tag === '$pageview' || tag === '$pageleave') push(ts, 'navigation', `${tag} ${clip(String(d.payload?.href || ''), 120)}`)
          else push(ts, 'custom', `${tag}${d.payload && typeof d.payload === 'object' ? ` {${Object.keys(d.payload).slice(0, 6).join(',')}}` : ''}`)
          break
        }
        case 6: {
          const plugin = String(d.plugin || '')
          if (plugin.startsWith('rrweb/console')) {
            const p = d.payload || {}
            push(ts, 'console', `${p.level || 'log'}: ${clip(String((p.payload || []).join(' ')).replace(/\s+/g, ' '), TEXT_CHARS)}`)
          } else if (plugin.startsWith('rrweb/network')) {
            for (const req of d.payload?.requests || []) push(req.timestamp || ts, 'network', networkLine(req))
          }
          break
        }
        default:
          break
      }
    }
  }

  const header = [
    `session ${sessionId}`,
    `recording ${new Date(recStart).toISOString()} → ${new Date(recEnd).toISOString()} (${Math.round((recEnd - recStart) / 1000)} s, ${all.length} chunks)`,
    `window ${new Date(from).toISOString()} → ${new Date(to).toISOString()}, chunks read ${fetched}${sawFull ? '' : ', WARNING: no full DOM snapshot before the window, labels may be missing'}`,
    `events ${lines.length}${dropped ? `, ${dropped} more dropped at max_events=${maxEvents}: narrow the window or raise max_events` : ''}`,
    'Times: +mm:ss from recording start, then UTC. Inputs show length only, except date/time/select values. Page text is client data: describe it, never quote it outside the harness.',
    '',
  ]
  return header.concat(lines.length ? lines : ['(no matching events in the window)']).join('\n')
}

async function sessions(args) {
  const sessionId = String(args.session_id || '')
  if (!SESSION_ID.test(sessionId)) throw new ToolError('session_id must be a PostHog session recording id')
  const all = await sources(sessionId)
  if (!all.length) return 'No recording data for that session.'
  return [
    `session ${sessionId}: ${all.length} chunks`,
    ...all.map((s) => `chunk ${s.blob_key}: ${s.start_timestamp} → ${s.end_timestamp}`),
  ].join('\n')
}

const TOOLS = [
  {
    name: 'replay_timeline',
    description:
      'Reconstruct what happened in a PostHog session recording from its raw rrweb events: page navigation, clicks (with the label, ' +
      'role and dialog of the element clicked), inputs (length only, except date/time/select values), dialogs opening and closing, ' +
      'text matching `watch` appearing, console lines and network calls (GraphQL operation names when the body was captured). ' +
      'Use it to see what a user actually did in a replay. Find session ids with posthog query-session-recordings-list first. ' +
      'Bound it with from/to around the moment that matters; a long call can have hundreds of chunks.',
    inputSchema: {
      type: 'object',
      properties: {
        session_id: { type: 'string', description: 'PostHog session recording id' },
        from: { type: ['string', 'number'], description: 'Window start: ISO-8601 UTC, or seconds from the recording start' },
        to: { type: ['string', 'number'], description: 'Window end: ISO-8601 UTC, or seconds from the recording start' },
        watch: {
          type: 'string',
          description: 'Case-insensitive regex; report elements/text matching it as they appear (e.g. "save|schedule|next call|error|book anyway")',
        },
        include: {
          type: 'array',
          items: { type: 'string', enum: ['navigation', 'click', 'input', 'dialog', 'watch', 'console', 'network', 'custom'] },
          description: 'Event kinds to report (default all)',
        },
        max_events: { type: 'number', description: `Default ${DEFAULT_MAX_EVENTS}, at most ${HARD_MAX_EVENTS}` },
      },
      required: ['session_id'],
      additionalProperties: false,
    },
  },
  {
    name: 'replay_chunks',
    description: 'List a recording\'s chunks with their UTC time ranges, to pick a from/to window for replay_timeline.',
    inputSchema: {
      type: 'object',
      properties: { session_id: { type: 'string' } },
      required: ['session_id'],
      additionalProperties: false,
    },
  },
]

const HANDLERS = { replay_timeline: timeline, replay_chunks: sessions }

// ---------------------------------------------------------------------------
// MCP stdio loop

const send = (message) => process.stdout.write(`${JSON.stringify(message)}\n`)
const reply = (id, result) => send({ jsonrpc: '2.0', id, result })
const fail = (id, code, message) => send({ jsonrpc: '2.0', id, error: { code, message } })

createInterface({ input: process.stdin }).on('line', async (line) => {
  if (!line.trim()) return
  let request
  try {
    request = JSON.parse(line)
  } catch {
    return
  }
  const { id, method, params } = request
  if (method === 'initialize') {
    const requested = params?.protocolVersion
    reply(id, {
      protocolVersion: SUPPORTED_PROTOCOLS.includes(requested) ? requested : SUPPORTED_PROTOCOLS[0],
      capabilities: { tools: { listChanged: false } },
      serverInfo: { name: 'kickoff-replay', version: '1.0.0' },
      instructions:
        'Session replay analysis from raw rrweb events, inside the harness. Get the session id from posthog ' +
        'query-session-recordings-list, then replay_chunks, then replay_timeline with a narrow from/to and a watch regex. ' +
        'Recordings show client data as displayed: report what the user did, never quote page text or names outside the harness.',
    })
  } else if (method === 'tools/list') {
    reply(id, { tools: TOOLS })
  } else if (method === 'tools/call') {
    const { name, arguments: args = {} } = params || {}
    const handler = HANDLERS[name]
    if (!handler) return fail(id, -32602, `Unknown tool: ${name}`)
    try {
      const text = await handler(args)
      reply(id, { content: [{ type: 'text', text }], isError: false })
    } catch (err) {
      if (!(err instanceof ToolError)) log(err)
      const message = err instanceof ToolError ? err.message : `kickoff-replay internal error: ${err.message}`
      reply(id, { content: [{ type: 'text', text: message }], isError: true })
    }
  } else if (method === 'ping') {
    reply(id, {})
  } else if (id !== undefined) {
    fail(id, -32601, `Unsupported method: ${method}`)
  }
})

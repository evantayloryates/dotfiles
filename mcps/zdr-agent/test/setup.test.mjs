import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'

// A harness that is slow to start a run, the way it is after macOS has paged
// it out: each test scripts delays and what a timed-out create leaves behind.
async function slowHarness() {
  const state = { delay: {}, sessions: [], messages: {}, deleted: [], calls: [], promptLands: true, createLands: true }
  const server = createServer((req, res) => {
    let raw = ''
    req.on('data', (c) => (raw += c))
    req.on('end', () => {
      const key = `${req.method} ${req.url.split('?')[0]}`
      state.calls.push(key)
      const send = (code, body) => {
        if (res.destroyed) return
        res.writeHead(code, { 'content-type': 'application/json' })
        res.end(body === undefined ? '' : JSON.stringify(body))
      }
      const later = (fn) => setTimeout(fn, state.delay[key] || 0)
      if (key === 'GET /mcp') return later(() => send(200, { kickoffdb: { status: 'connected' } }))
      if (key === 'POST /session') {
        const id = `ses_new${state.sessions.length}`
        const { title } = JSON.parse(raw)
        // The harness finishes the create even when the caller gave up waiting.
        return later(() => {
          if (state.createLands) state.sessions.unshift({ id, title, time: { created: Date.now() } })
          send(200, { id })
        })
      }
      if (key === 'GET /session') return send(200, state.sessions)
      if (key === 'GET /session/status') return send(200, {})
      const m = req.url.match(/^\/session\/(ses_\w+)(\/[a-z_]+)?$/)
      if (m && m[2] === '/prompt_async') {
        return later(() => {
          if (state.promptLands) {
            state.messages[m[1]] = [
              { info: { id: 'msg_u', role: 'user' }, parts: [{ type: 'text', text: 'q' }] },
              {
                info: { id: 'msg_a', role: 'assistant', parentID: 'msg_u', agent: 'zdr', time: { completed: 2 }, finish: 'stop' },
                parts: [{ type: 'text', text: 'the answer' }],
              },
            ]
          }
          send(204)
        })
      }
      if (m && m[2] === '/message') return send(200, state.messages[m[1]] || [])
      if (m && req.method === 'DELETE') {
        state.deleted.push(m[1])
        state.sessions = state.sessions.filter((s) => s.id !== m[1])
        return send(200, true)
      }
      if (m) return send(200, { id: m[1], agent: state.messages[m[1]] ? 'zdr' : undefined })
      send(404, {})
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  return { state, server, url: `http://127.0.0.1:${server.address().port}` }
}

test('starting a run on a slow harness', async (t) => {
  const { state, server, url } = await slowHarness()
  t.after(() => server.close())
  // Read when harness.mjs is first imported: this file runs in its own process.
  process.env.ZDR_HARNESS_URL = url
  process.env.ZDR_POLL_MS = '5'
  process.env.ZDR_SETTLE_MS = '60'
  process.env.ZDR_ASK_TIMEOUT_MS = '2000'
  process.env.ZDR_REQUEST_TIMEOUT_MS = '100'
  process.env.ZDR_SETUP_TIMEOUT_MS = '1000'
  process.env.ZDR_ADOPT_MS = '300'
  const { ask, readSession } = await import('../src/harness.mjs')
  const signal = new AbortController().signal
  const reset = () => {
    Object.assign(state, { delay: {}, sessions: [], messages: {}, deleted: [], calls: [], promptLands: true, createLands: true })
  }

  await t.test('waits past one request timeout while the harness pages back in', async () => {
    reset()
    state.delay = { 'GET /mcp': 250, 'POST /session': 250, [`POST /session/ses_new0/prompt_async`]: 250 }
    const out = await ask({ question: 'q' }, signal)
    assert.match(out, /^the answer/)
    assert.equal(state.sessions.length, 1)
  })

  await t.test('adopts the session a timed-out create left behind', async () => {
    reset()
    state.delay = { 'POST /session': 1100 }
    const out = await ask({ question: 'q' }, signal)
    assert.match(out, /^the answer/)
    assert.match(out, /session_id: ses_new0/)
    assert.equal(state.calls.filter((c) => c === 'POST /session').length, 1)
  })

  await t.test('a create that never lands fails clearly and safely', async () => {
    reset()
    state.createLands = false
    state.delay = { 'POST /session': 1100 }
    await assert.rejects(ask({ question: 'q' }, signal), /too slow to start.*safe to ask again/s)
  })

  await t.test('a question that never lands removes the empty session', async () => {
    reset()
    state.promptLands = false
    state.delay = { 'POST /session/ses_new0/prompt_async': 1100 }
    await assert.rejects(ask({ question: 'q' }, signal), /too slow to start/)
    assert.deepEqual(state.deleted, ['ses_new0'])
  })

  await t.test('a question that lands late is still answered', async () => {
    reset()
    state.delay = { 'POST /session/ses_new0/prompt_async': 1100 }
    const out = await ask({ question: 'q' }, signal)
    assert.match(out, /^the answer/)
    assert.deepEqual(state.deleted, [])
  })

  await t.test('two identical questions do not share a session', async () => {
    reset()
    await ask({ question: 'same' }, signal)
    await ask({ question: 'same' }, signal)
    const [a, b] = state.sessions.map((s) => s.title)
    assert.notEqual(a, b)
  })

  await t.test('reading an empty session says nothing ran', async () => {
    reset()
    state.sessions = [{ id: 'ses_empty', title: 't', time: { created: 1 } }]
    await assert.rejects(readSession('ses_empty', signal), /never received a question/)
  })
})

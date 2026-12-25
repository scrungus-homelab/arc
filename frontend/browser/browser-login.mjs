import { chromium } from 'playwright'
import { serve } from './fixture.mjs'
import assert from 'node:assert/strict'
const fixture = await serve()
const origin = 'https://u1234567890123456789.arc.lab'
const browser = await chromium.launch()
try {
  const context = await browser.newContext()
  const p = await context.newPage()
  p.setDefaultTimeout(10000)
  const state = 'A'.repeat(43)
  let done = false
  let stranded = true
  await context.route('**/*', async (route) => {
    const r = route.request(),
      u = new URL(r.url())
    if (u.origin === 'http://127.0.0.1:1455') return route.continue()
    if (u.origin !== origin) return route.abort()
    const path = u.pathname
    if (path === '/_arc/session')
      return route.fulfill({
        json: { id: 'demo', csrf: 'test', expires: new Date(Date.now() + 60000) },
      })
    if (path.startsWith('/codex/')) {
      if (path === '/codex/cancel') {
        assert.equal(r.headers()['x-arc-csrf'], 'test')
        assert.deepEqual(r.postDataJSON(), { attempt: 'old-tab' })
        stranded = false
        return route.fulfill({ json: { state: 'cancelling' } })
      }
      if (path === '/codex/status' && stranded)
        return route.fulfill({
          json: { state: 'connecting', available: false, attempt: 'old-tab', method: 'connect' },
        })
      if (path === '/codex/status')
        return route.fulfill({ json: { state: 'disconnected', available: true } })
      if (path === '/codex/browser') return route.fulfill({ json: { handle: 'opaque' } })
      if (path === '/codex/callback') {
        assert.equal(r.headers()['x-arc-csrf'], 'test')
        assert.deepEqual(r.postDataJSON(), { handle: 'opaque', code: 'test', state })
        done = true
        return route.fulfill({ json: {} })
      }
      return route.fulfill({
        json: done
          ? { state: 'connected' }
          : {
              state: 'connecting',
              browser: 'https://auth.openai.com/oauth/authorize?state=' + state,
            },
      })
    }
    const response = await route.fetch({ url: fixture.url + path + u.search })
    if (path === '/')
      return route.fulfill({
        response,
        body: (await response.text()).replace('<html ', '<html data-routed '),
      })
    return route.fulfill({ response })
  })
  await p.goto(origin)
  await p.getByText('Device-code sign-in started', { exact: false }).waitFor()
  await p.getByText('Cancel login').click()
  await p.getByText('Browser sign-in').click()
  await p.getByText('Helper running', { exact: false }).click()
  await p.getByText('Open helper').click()
  await p.getByText('Sign in with ChatGPT', { exact: false }).waitFor()
  const cb = await context.newPage()
  await cb.goto('http://127.0.0.1:1455/auth/callback?code=test&state=wrong')
  assert.equal(done, false)
  await cb.goto('http://127.0.0.1:1455/auth/callback?code=test&state=' + state)
  await p.getByText('Codex · connected').waitFor()
  console.log('Browser callback and CSRF passed')
} finally {
  await browser.close()
  await fixture.close()
}

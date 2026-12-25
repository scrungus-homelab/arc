import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { serve } from './fixture.mjs'

test('review and annotate an objective without submitting, then ask about research', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(5000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  fixture.state.api.repositories = [{ name: 'sample', repository: 'example/sample' }]
  const messages = [],
    sent = []
  await page.route('**/api', (route) => {
    const r = route.request()
    if (r.method() !== 'POST') return route.continue()
    const b = r.postDataJSON()
    assert.equal(b.action, 'chat')
    assert.equal(r.headers()['x-arc-control'], '1')
    if (b.verb === 'send') {
      sent.push(b)
      messages.push({
        ...b,
        checks:
          b.kind === 'evaluator'
            ? [{ path: 'result.txt', test: 'equals', value: '42' }]
            : undefined,
        state: b.body === 'Long review' ? 'running' : 'answered',
        tool_calls: 31,
        answer:
          b.kind === 'question'
            ? 'Still running.'
            : b.parent
              ? 'Time 500 correct lookups.'
              : 'Time 100 lookups.',
        created: new Date().toISOString(),
      })
    } else if (b.verb === 'cancel') {
      Object.assign(
        messages.find((x) => x.request === b.request),
        { state: 'unknown', stop_reason: 'cancelled', answer: 'Saved partial text', reserved: 320 },
      )
    } else if (b.verb !== 'read') messages.find((x) => x.request === b.request).review = b.verb
    return route.fulfill({
      json: { checks_editable: true, thread: 'id', status: 'Draft', spent: 20, messages },
    })
  })
  await page.goto(fixture.url)
  await page.click('#add')
  await page.selectOption('#repo-picker', 'sample')
  await page.fill('[name=objective]', 'Speed up queries')
  await page.fill('[name=budget]', '50000')
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  await click('Chat about this')
  await page.getByLabel('Message', { exact: true }).fill('Focus on query latency')
  await click('Generate objective')
  const field = page.getByLabel('Objective preview')
  await field.waitFor()
  assert.equal(sent[0].body, 'Focus on query latency')
  assert.equal(await field.inputValue(), 'Time 100 lookups.')
  await field.evaluate((el) => el.setSelectionRange(5, 8))
  await page.getByLabel('Annotation').fill('Make it 500')
  await click('Add comment')
  await click('Close')
  await click('Chat about this')
  await page
    .getByText(/Make it 500/)
    .first()
    .waitFor()
  await click('Revise with feedback')
  await page.getByText('Compare with previous revision').waitFor()
  assert.match(sent[1].body, /100.*Make it 500/)
  assert.equal(await page.locator('[name=objective]').inputValue(), 'Speed up queries')
  await click('Use in form')
  await page.locator('#draft-chat').waitFor({ state: 'hidden' })
  assert.equal(await page.locator('[name=objective]').inputValue(), 'Time 500 correct lookups.')
  assert.equal(await page.locator('[name=budget]').inputValue(), '50000')
  await click('Chat about this')
  await click('Generate objective')
  await click('Reject')
  await page.locator('#draft-chat .chat-review').waitFor({ state: 'hidden' })
  await click('Close')
  await click('Chat about this')
  await click('Draft evaluator')
  await click('Use in form')
  await page.locator('#draft-chat').waitFor({ state: 'hidden' })
  assert.equal(await page.locator('#check-list input').inputValue(), 'result.txt')
  assert.equal(await page.locator('#check-list textarea').inputValue(), '42')
  assert.equal(sent[0].draft, sent.at(-1).draft)
  await page.click('#cancel')
  await page.locator('[data-research]').first().click()
  await page.click('#research-chat summary')
  await page.waitForURL(/view=chat/)
  await page.reload()
  await page.getByLabel('Message', { exact: true }).waitFor()
  await page.goBack()
  await page.locator('#research').waitFor({ state: 'hidden' })
  await page.goForward()
  await page.locator('#campaign-conversation textarea').first().fill('Which step?')
  await click('Send')
  await page.getByText('Still running.').waitFor()
  assert.ok(sent.at(-1).campaign)
  await page.locator('#campaign-conversation textarea').first().fill('Long review')
  await click('Send')
  await page.locator('#campaign-conversation .chat-spinner').waitFor()
  await page.getByText(/31 tool calls/).waitFor()
  messages.at(-1).disconnected = true
  await page.getByText('Reconnecting…', { exact: true }).waitFor()
  messages.at(-1).settling = true
  await page.getByText('Recording usage…', { exact: true }).waitFor()
  assert.ok(await page.getByRole('button', { name: 'Stop reply' }).isDisabled())
  messages.at(-1).disconnected = messages.at(-1).settling = false
  await page.getByText('Working…', { exact: true }).waitFor()
  await click('Stop reply')
  await page.getByText(/320 tokens held/).waitFor()
  await page.getByText('Saved partial text').waitFor()
  assert.ok(await page.locator('#campaign-conversation .chat-spinner').isHidden())
  assert.ok(await page.getByRole('button', { name: 'Send', exact: true }).isEnabled())
  assert.deepEqual(fixture.state.writes, [])
  assert.deepEqual(errors, [])
})
test('lost send acknowledgements reconcile without replay and keep the composer and citations', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(5500)
  let sends = 0,
    reads = 0,
    active
  await p.route('**/api', (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    const b = route.request().postDataJSON()
    if (b.verb === 'send') {
      sends++
      active = {
        ...b,
        created: new Date().toISOString(),
        state: 'running',
        answer: 'Looking',
        sources: [{ commit: 'a'.repeat(40), line: 1, path: 'README.md' }],
      }
      return route.abort('connectionreset')
    }
    reads++
    if (b.tracking && active.state === 'running')
      return route.fulfill({ json: { update: { ...active, observed_tokens: reads } } })
    return route.fulfill({
      json: {
        status: 'running',
        spent: 0,
        thread: 't',
        messages: active ? [active] : [],
        repository: 'org/demo',
      },
    })
  })
  await p.goto(fixture.url)
  await p.locator('[data-research]').click()
  const toggle = p.locator('#research-chat > summary')
  await toggle.click()
  const input = p.getByLabel('Message', { exact: true })
  await input.fill('check the README for me')
  await p.getByRole('button', { name: 'Send', exact: true }).click()
  await p.getByText('Working…', { exact: true }).waitFor()
  assert.equal(sends, 1)
  assert.equal(await input.inputValue(), '')
  await p.locator('.chat-reply summary').click()
  await input.fill('Next question')
  await p.waitForTimeout(1250)
  assert.ok(reads >= 3)
  assert.equal(await p.locator('.chat-reply details').evaluate((n) => n.open), true)
  active.state = 'answered'
  await p.locator('.chat-spinner').waitFor({ state: 'hidden' })
  await toggle.click()
  await input.waitFor({ state: 'detached' })
  await toggle.click()
  assert.equal(await input.inputValue(), 'Next question')
  await p.getByRole('button', { name: /Send as guidance/ }).click()
  assert.equal(await p.locator('#proposal [name=body]').inputValue(), 'Next question')
  assert.equal(sends, 1)
})

test('a rejected chat read stops polling and offers a read-only retry', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(5000)
  let reads = 0
  await page.route('**/api', (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    assert.equal(route.request().postDataJSON().verb, 'read')
    if (++reads === 1) return route.fulfill({ status: 403, json: { error: 'Access unavailable' } })
    return route.fulfill({ json: { messages: [], spent: 0, status: 'Paused' } })
  })
  await page.goto(fixture.url)
  await page.locator('[data-research]').click()
  await page.click('#research-chat summary')
  await page.getByText('Access unavailable').waitFor()
  await page.getByLabel('Message', { exact: true }).fill('Waiting')
  const send = page.getByRole('button', { name: 'Send', exact: true })
  assert.ok(await send.isDisabled())
  await page.waitForTimeout(2700)
  assert.equal(reads, 1)
  await page.getByRole('button', { name: 'Refresh chat' }).click()
  await page.getByText(/0 chat tokens/).waitFor()
  assert.ok(await send.isEnabled())
  assert.equal(reads, 2)
  assert.equal(await page.getByLabel('Message', { exact: true }).inputValue(), 'Waiting')
})

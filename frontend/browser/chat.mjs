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
      if (b.body === 'Simulate an oversized request') return route.fulfill({ status: 413 })
      sent.push(b)
      messages.push({
        ...b,
        proposal: b.body.startsWith('Design and implement')
          ? { checks: [{ path: 'result.txt', test: 'equals', value: '42' }] }
          : b.body.startsWith('Propose a campaign mission') || b.parent
            ? { mission: b.parent ? 'Time 500 correct lookups.' : 'Time 100 lookups.' }
            : undefined,
        state: b.body === 'Long review' ? 'running' : 'answered',
        tool_calls: 31,
        answer:
          !b.parent &&
          !b.body.startsWith('Propose a campaign mission') &&
          !b.body.startsWith('Design and implement')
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
  await click('Generate mission')
  const field = page.getByLabel('Mission preview')
  await field.waitFor()
  assert.match(sent[0].body, /Focus on query latency/)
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
  await click('Generate mission')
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
  await page.locator('[data-chat]').click()
  await page.waitForURL(/view=chat/)
  await page.reload()
  await page.getByLabel('Message', { exact: true }).waitFor()
  await page.goBack()
  await page.locator('#research').waitFor({ state: 'hidden' })
  await page.goForward()
  const longMessage = 'Which step? 🌍 '.repeat(750) + 'End of question.'
  const composer = page.locator('#campaign-conversation textarea').first()
  assert.equal(await composer.getAttribute('maxlength'), null)
  await composer.fill('Simulate an oversized request')
  await click('Send')
  await page.getByText(/This request is too large/).waitFor()
  assert.equal(await composer.inputValue(), 'Simulate an oversized request')
  await composer.fill(longMessage)
  await click('Send')
  await page.getByText('Still running.').waitFor()
  assert.equal(sent.at(-1).body, longMessage)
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
  const toggle = p.locator('[data-chat]')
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
  assert.equal(await p.getByLabel('Use draft as').count(), 0)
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
  await page.locator('[data-chat]').click()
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

test('completed briefing, independent review, chat recovery and cited research', async (t) => {
  const { scenario } = await import('./briefing.mjs')
  const fixture = await scenario()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(4000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  await page.goto(fixture.url)
  await page.getByText('Search latency fell 22%', { exact: true }).first().waitFor()
  assert.equal(await page.getByText('Ready to start').count(), 0)
  assert.equal(await page.getByRole('button', { name: 'Start', exact: true }).count(), 0)
  await click('Analist')
  await page.getByRole('heading', { name: 'The gain holds on this test set' }).waitFor()
  await click('Chat')
  await page.getByText('Why do you recommend stopping?').waitFor()
  const input = page.getByLabel('Message', { exact: true })
  await input.fill('Keep this draft')
  await click('Full screen')
  assert.equal(await page.locator('.center').isVisible(), false)
  await page.keyboard.press('Escape')
  assert.equal(await input.inputValue(), 'Keep this draft')
  await click('Send')
  await page.getByText(/No tokens charged/).waitFor()
  await click('Edit message')
  assert.equal(await input.inputValue(), 'Keep this draft')
  await input.fill('A different draft')
  await click('Retry')
  await page.locator('.chat-failed').nth(1).waitFor()
  assert.equal(await input.inputValue(), 'A different draft')
  assert.equal(await page.getByRole('button', { name: 'Retry', exact: true }).count(), 1)
  const sent = fixture.calls.filter((m) => m.verb === 'send')
  assert.equal(sent.length, 2)
  assert.notEqual(sent[0].request, sent[1].request)
  await click('Close')
  await click('Research')
  await page.locator('#outcomes button').first().click()
  await click('Ask about this record')
  await page.getByText(/Including record #17/).waitFor()
  await input.fill('Why?')
  await click('Send')
  await page.locator('.chat-failed').nth(2).waitFor()
  assert.equal(fixture.calls.at(-1).selected, 17)
  await page.setViewportSize({ width: 390, height: 844 })
  await click('Close')
  await page.locator('.switch-campaign select').selectOption('jev')
  await page.getByText(/tokens over limit/).waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  assert.deepEqual(errors, [])
})

test('an indexed repository has leads, a completed campaign retains its stopping reason', async (t) => {
  const { scenario } = await import('./briefing.mjs')
  const fixture = await scenario()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 320, height: 720 } })
  page.setDefaultTimeout(4000)
  const { campaign, state, calls } = fixture
  Object.assign(campaign, {
    activity: 'paused',
    eligible: false,
    briefing: {},
    checks_editable: true,
    spent: 0,
    config: { ...campaign.config, objective: '' },
    github_project: { head: 'f'.repeat(40) },
    discovery_status: 'complete',
    discovery: { leads: 38, commissioned: false },
  })
  const sources = []
  state.research = (q) => {
    if (q.get('tool')) {
      sources.push(q.get('origin'))
      return { items: [] }
    }
    return { nodes: [], edges: [], frontier: [], usage: { tokens: 0, budget: 100000 } }
  }
  await page.goto(fixture.url)
  await page.getByText('Define the mission', { exact: true }).waitFor()
  await page.getByText(/38 unverified leads/).waitFor()
  await page.locator('[data-research]').click()
  await page.getByText('Repository indexed', { exact: true }).waitFor()
  await page.locator('#browse-sources').click()
  await page.getByText(/No matching claims/).waitFor()
  assert.deepEqual(sources, ['import'])
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320)
  assert.equal(calls.length, 0)
  campaign.activity = 'completed'
  campaign.briefing = {
    mastermind: {
      id: 19,
      kind: 'conclusion',
      author: 'mastermind',
      body: 'The gain did not replicate.',
      created: '2026-12-26T11:26:00Z',
    },
  }
  await page.goto(fixture.url)
  await page.getByRole('heading', { name: 'Why research stopped' }).waitFor()
  await page.getByText('The gain did not replicate.', { exact: true }).waitFor()
  await page.getByRole('button', { name: 'Analist', exact: true }).click()
  await page.getByText(/No independent assessment/).waitFor()
  assert.equal(calls.length, 0)
})

test('exhausted chat keeps the warning and leaves budget changes to Configure', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  fixture.state.chat = () => ({ thread: 'budget', spent: 100, remaining: 0, messages: [] })
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(5000)
  await page.goto(fixture.url + '/?campaign=jev&view=chat')
  await page.getByText('No tokens available for new replies. History is still available.').waitFor()
  assert.equal(await page.getByRole('button', { name: 'Review budget' }).count(), 0)
  assert.ok(await page.locator('.chat-send').isDisabled())
  assert.equal(await page.getByLabel('Use draft as').count(), 0)
  await page.getByRole('button', { name: 'Configure', exact: true }).click()
  await page.locator('#controls input[name=budget]').waitFor()
})

test('inline goal changes need explicit acceptance after editing', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const message = {
    request: 'goal',
    created: new Date().toISOString(),
    state: 'answered',
    kind: 'question',
    body: 'Prioritise short queries',
    answer: 'We could start with a held-out set.',
    suggestion: {
      payload: {
        kind: 'goal',
        change: 'focus',
        body: 'Evaluate short queries',
        why: 'You prioritised short queries.',
      },
      version: 1,
      impact: { active: 1, queued: 2 },
    },
  }
  const writes = []
  fixture.state.chat = (data) => {
    if (data.verb !== 'read') writes.push(data.verb)
    if (data.verb === 'edit') {
      message.suggestion.version++
      message.suggestion.payload.body = data.body
    }
    if (data.verb === 'accept') message.review = 'accepted'
    return { thread: 'thread', spent: 3, messages: [message] }
  }
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(6000)
  await page.goto(fixture.url + '/?campaign=jev&view=chat')
  const card = page.locator('.suggestion')
  await card.getByText('Evaluate short queries').waitFor()
  assert.equal(await page.getByLabel('Use draft as').count(), 0)
  await card.getByText('Edit', { exact: true }).click()
  assert.equal(await page.getByLabel('Edit suggestion').inputValue(), 'Evaluate short queries')
  await page.getByLabel('Edit suggestion').fill('Compare two-word queries')
  await card.getByText('Preview changes').click()
  await card.getByText('Compare two-word queries').waitFor()
  assert.deepEqual(writes, ['edit'])
  await card.getByText('Accept', { exact: true }).click()
  await page.getByText(/Mastermind · accepted/).waitFor()
  assert.deepEqual(writes, ['edit', 'accept'])
})

test('new decisions and reviews keep the earlier assessment and concern', async (t) => {
  const { scenario } = await import('./briefing.mjs')
  const fixture = await scenario()
  t.after(fixture.close)
  const { briefing } = fixture.campaign
  briefing.latest_decision = {
    ...briefing.mastermind,
    id: 18,
    kind: 'decision',
    body: 'Check cold starts.',
  }
  briefing.latest_review = {
    ...briefing.analist,
    id: 19,
    kind: 'report',
    body: 'Repeat scheduled.',
  }
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(4000)
  await page.goto(fixture.url)
  await page.getByText('Latest decision', { exact: true }).waitFor()
  await page.getByText('Check cold starts.', { exact: true }).waitFor()
  await page.getByText(/Last assessment/).waitFor()
  await page.getByRole('button', { name: 'Analist', exact: true }).click()
  await page.getByText('Latest review', { exact: true }).waitFor()
  await page.getByText('Repeat scheduled.', { exact: true }).waitFor()
  await page.getByText('Cold caches remain untested.', { exact: true }).waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
})

test('campaign replies format Markdown safely and preserve diagrams on small screens', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    permissions: ['clipboard-read', 'clipboard-write'],
  })
  page.setDefaultTimeout(5000)
  const diagram = '   root\n    ├' + '─'.repeat(80) + '┐\n'
  const answer = [
    '# Results',
    '',
    '**Check** the `score`.',
    '',
    '- First',
    '- Second',
    '',
    '| Test | Score |',
    '|---|---:|',
    '| Demo | 42 |',
    '',
    '```text\n' + diagram + '```',
    '',
    '[Evidence](https://example.org) [bad](javascript:alert(1))',
    '<img src="/unsafe"> ![hidden](https://example.org/pixel)',
  ].join('\n')
  fixture.state.chat = () => ({
    thread: 'formatted',
    spent: 20,
    remaining: 1000,
    messages: [
      {
        request: 'reply',
        kind: 'question',
        state: 'answered',
        created: new Date().toISOString(),
        body: 'Review',
        answer,
      },
    ],
  })
  await page.goto(fixture.url + '/?campaign=jev&view=chat')
  const reply = page.locator('.chat-reply')
  assert.equal(await reply.locator('h1').textContent(), 'Results')
  assert.equal(await reply.locator('strong').textContent(), 'Check')
  assert.equal(await reply.locator('li').count(), 2)
  assert.equal(await reply.locator('td').last().textContent(), '42')
  assert.ok(await reply.locator('.chat-table').evaluate((n) => n.scrollWidth === n.clientWidth))
  assert.equal(await reply.locator('a').count(), 1)
  assert.equal(await reply.locator('a').getAttribute('rel'), 'noopener noreferrer')
  assert.equal(await reply.locator('img, script').count(), 0)
  assert.ok(await reply.locator('pre').evaluate((n) => n.scrollWidth > n.clientWidth))
  assert.ok(await page.locator('.chat-log').evaluate((n) => n.scrollWidth === n.clientWidth))
  await reply.getByRole('button', { name: 'Copy code' }).click()
  await reply.getByText('Copied', { exact: true }).waitFor()
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), diagram)
})

test('reply to either side, remove, send and download arbitrary files after reload', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(6000)
  const messages = [
    {
      request: 'first',
      kind: 'question',
      state: 'answered',
      body: 'What changed?',
      answer: 'A new baseline.',
      created: new Date().toISOString(),
    },
  ]
  let sent
  fixture.state.chat = (d) => {
    if (d.verb === 'send') {
      sent = d
      messages.push({
        ...d,
        reply_to: { ...d.reply_to, text: messages[0].answer },
        attachments: [{ name: 'data.bin', size: 3 }],
        state: 'answered',
        answer: 'Saved.',
        created: new Date().toISOString(),
      })
    }
    if (d.verb === 'attachment') return sent.attachments[d.index]
    return { thread: 'test', spent: 0, remaining: 10000, messages }
  }
  await page.goto(fixture.url + '/?campaign=jev&view=chat')
  await page.locator('.chat-human .chat-respond').click()
  await page.getByText(/× +You · What changed/).click()
  await page.locator('.chat-reply .chat-respond').click()
  const picker = page.locator('.chat-compose input[type=file]')
  const file = {
    name: 'data.bin',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from([0, 1, 255]),
  }
  await picker.setInputFiles([file, { ...file, name: 'unused.csv' }])
  await page.getByLabel('Remove unused.csv').click()
  await page.locator('.chat-send').click()
  await page.getByText('Saved.', { exact: true }).waitFor()
  assert.deepEqual(sent.reply_to, { request: 'first', role: 'assistant' })
  assert.deepEqual(sent.attachments, [{ name: 'data.bin', data: 'AAH/' }])
  assert.equal(sent.body, '')
  assert.equal(await page.locator('.chat-tray button').count(), 0)
  await page.reload()
  await page.locator('.chat-human .chat-quote').click()
  const downloaded = page.waitForEvent('download')
  await page.locator('.chat-human .chat-file').click()
  const download = await downloaded
  assert.equal(download.suggestedFilename(), 'data.bin')
  assert.deepEqual(
    await (await import('node:fs/promises')).readFile(await download.path()),
    file.buffer,
  )
})

test('normal conversation can propose a validated evaluator and prose never becomes a draft', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const input = {
    request: 'question',
    kind: 'evaluator',
    body: 'Design a replay',
    state: 'answered',
    answer: 'Question: Which reference?',
    created: new Date().toISOString(),
    objective: 'Find useful results',
  }
  const messages = [input]
  const calls = []
  fixture.state.chat = (b) => {
    if (b.verb !== 'read') calls.push(b)
    if (b.verb === 'send')
      messages.push({
        ...input,
        ...b,
        answer: 'Replay the accepted baseline',
        evaluator_digest: 'abc',
        proposal: {
          program: {
            method: 'Replay the accepted baseline',
            paths: ['a'],
            source: 'def evaluate(baseline, candidate): pass',
            cases: ['passed', 'failed', 'measured'].map((expect) => ({ expect })),
          },
        },
      })
    if (b.verb === 'validate_evaluator') messages.at(-1).validated = b.digest
    if (b.verb === 'install_evaluator')
      Object.assign(messages.at(-1), { review: 'accepted', installed: b.digest })
    return {
      thread: 'chat',
      objective: input.objective,
      paused: true,
      checks_editable: true,
      messages,
    }
  }
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(6000)
  await page.goto(fixture.url + '/?campaign=jev&view=chat')
  const button = (name) => page.getByRole('button', { name, exact: true })
  await button('Send').waitFor()
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill('Use the incumbent')
  await button('Send').click()
  await button('Validate evaluator').waitFor()
  assert.equal(calls[0].parent, undefined)
  assert.equal(calls[0].kind, 'question')
  assert.equal(await button('Approve and install').count(), 0)
  await button('Validate evaluator').click()
  await button('Approve and install').click()
  await page.getByText(/Evaluator installed/).waitFor()
  assert.deepEqual(
    calls.map((b) => b.verb),
    ['send', 'validate_evaluator', 'install_evaluator'],
  )
  assert.equal(calls.at(-1).digest, 'abc')
  messages.splice(1, 1, {
    ...input,
    request: 'legacy',
    review: 'accepted',
    body: 'I already answered',
    answer: 'You already selected A.',
  })
  await page.reload()
  await page.getByText('You already selected A.').waitFor()
  assert.equal(await page.getByText(/· accepted/).count(), 0)
  assert.equal(await button('Download evaluator').count(), 0)
  assert.equal(await page.locator('.chat-review').count(), 0)
})

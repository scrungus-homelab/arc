// Intercept control requests at the browser boundary. Nothing leaves loopback.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { serve } from './fixture.mjs'
test('live-mode eligibility, confirmations, telemetry recovery and immutable cursors', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(5000)
  const { api } = fixture.state
  const campaign = api.campaigns[3]
  const button = (name) => p.getByRole('button', { name, exact: true })
  campaign.approved = null
  api.older.work = api.work.at(-1).operation
  api.older.audit = '123'
  api.profile.recovery = { allowed: true, observed: '2026-01-01', status: 'login_required' }
  const calls = [],
    queries = [],
    errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  await p.route('**/*', async (route) => {
    const r = route.request()
    const url = new URL(r.url())
    if (url.origin !== fixture.url) {
      errors.push('External request')
      return route.abort()
    }
    if (url.pathname === '/package-review') return route.continue()
    if (r.method() === 'POST') {
      if (url.pathname === '/models') {
        assert.equal(r.headers()['x-arc-control'], '1')
        assert.deepEqual(r.postDataJSON(), {})
        return route.fulfill({ json: { models: ['demo', 'extra'] } })
      }
      calls.push({
        path: url.pathname,
        body: r.postDataJSON(),
        header: r.headers()['x-arc-control'],
      })
      return route.fulfill({ json: {} })
    }
    if (url.pathname === '/api') queries.push(Object.fromEntries(url.searchParams))
    return route.continue()
  })
  await p.goto(fixture.url + '/?campaign=' + campaign.name)
  await p.getByText('GitHub App · ' + campaign.repository, { exact: true }).waitFor()
  await button('Refresh existing session').click()
  await p.waitForFunction(() => !document.querySelector('.warning button')?.disabled)
  assert.equal(calls[0].path, '/refresh')
  assert.equal(calls[0].body.observed, api.profile.recovery.observed)
  await button('Trials and history').click()
  await p.locator('.ledger select').waitFor()
  assert.equal(queries.at(-1).history, campaign.name)
  await p.locator('.ledger select').selectOption('')
  await button('Older').click()
  await p.getByText('Page 2').waitFor()
  await button('Operator history').click()
  await button('Older').click()
  await p.getByText('Page 2').waitFor()
  assert.deepEqual(queries.at(-1), api.older)
  await button('Newer').click()
  await p.getByText('Page 1').waitFor()
  assert.deepEqual(queries.at(-1), { work: api.older.work })
  const refresh = async () => {
    const pending = p.waitForResponse(fixture.url + '/api?work=' + api.older.work)
    await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
    await pending
  }
  async function action(label, action) {
    const trigger = button(label)
    await trigger.waitFor()
    if (action === 'stop') {
      await trigger.click()
      await p.locator('#confirm').waitFor()
    }
    const [response] = await Promise.all([
      p.waitForResponse(
        (r) =>
          r.request().method() === 'POST' &&
          new URL(r.url()).pathname === '/api' &&
          r.request().postDataJSON().action === action,
      ),
      action === 'stop' ? p.click('#confirm') : trigger.click(),
    ])
    assert.equal(response.status(), 200)
    await p.locator('#editor').waitFor({ state: 'hidden' })
    assert.equal(calls.at(-1).body.action, action)
    assert.equal(calls.at(-1).body.revision, campaign.revision)
    assert.equal(calls.at(-1).body.name, campaign.name)
  }
  await action('Start', 'approve')
  assert.ok(!('reason' in calls.at(-1).body))
  campaign.approved = 5
  await refresh()
  await action('Resume', 'resume')
  await button('Configure').click()
  const model = p.locator('select[name=model]')
  await model.locator('option[value=extra]').waitFor({ state: 'attached' })
  assert.equal(await model.inputValue(), campaign.config.model)
  await model.selectOption('extra')
  await p.locator('input[name=budget]').fill('2300000')
  await p.selectOption('#controls select[name=concurrency]', '1')
  await p.click('#resource-limits summary')
  assert.equal(await p.locator('#controls [data-limit=priority]').count(), 0)
  const input = p.locator('#controls [data-limit=cpu_milli]')
  await input.fill('3000')
  campaign.revision = 6
  await refresh()
  assert.equal(await input.inputValue(), '3000')
  p.once('dialog', (dialog) => dialog.accept())
  await p.click('#confirm')
  await p.locator('#editor').waitFor({ state: 'hidden' })
  assert.equal(calls.at(-1).body.model, 'extra')
  assert.equal(calls.at(-1).body.new_budget, 2300000)
  assert.equal(calls.at(-1).body.concurrency, 1)
  assert.deepEqual(calls.at(-1).body.resources, { cpu_milli: 3000 })
  assert.equal(calls.at(-1).body.revision, 5)
  campaign.desired = 'running'
  await refresh()
  await action('Pause', 'pause')
  await p.getByText('More', { exact: true }).click()
  await action('Stop permanently', 'stop')
  assert.ok(calls.every((c) => c.header === '1' && c.body.request))
  assert.equal(new Set(calls.map((c) => c.body.request)).size, 6)
  await p.click('[data-campaign=jev]')
  assert.equal(
    await p
      .locator('nav[aria-label="Campaign actions"] button:enabled')
      .filter({ hasText: /^Resume$|^Start$/ })
      .count(),
    0,
  )
  await p.goBack()
  await p.locator('[data-campaign=talon-sched][aria-pressed=true]').waitFor()
  assert.deepEqual(errors, [])
  assert.deepEqual(fixture.state.writes, [])
})

test('reviewed limit, start checks and package comparison', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(6000)
  const c = fixture.state.api.campaigns[3]
  c.toolkit = {
    epoch: 3,
    inventory: ['go@1.27.5'],
    waiting: 2,
    builds: [
      {
        state: 'failed',
        requirements: ['node@22.22.0'],
        remedy: 'Retry when build capacity is available.',
      },
    ],
  }
  c.capacity_status = {
    inference: { configured: 2, effective: 2, occupied: 1 },
    evaluations: { running: 1, queued: 0 },
    available: 5000,
    reserved: 5000,
    waiting: 'Waiting for dependencies',
  }
  c.agents = [
    {
      agent: 'test',
      role: 'worker',
      state: 'submitted',
      investigation: 42,
      task: 'Review inputs',
      elapsed_seconds: 12,
      cancelling: true,
    },
  ]
  c.ceiling = 630000
  c.eligible = false
  c.admission = { issues: ['Set model in Configure.'], remaining: 10000, required: 1 }
  c.upstream.package_changed = true
  let ahead = true
  let checks = 0
  await p.route('**/package-review', (route) => {
    checks++
    assert.deepEqual(route.request().postDataJSON(), { name: c.name })
    assert.equal(route.request().headers()['x-arc-control'], '1')
    return route.fulfill({
      json: {
        main: 'a'.repeat(40),
        package: c.package,
        relation: ahead ? 'ahead' : 'behind',
        different: 1,
        paths: ahead ? [] : ['.arc/example.py'],
        total: ahead ? 0 : 1,
      },
    })
  })
  await p.goto(fixture.url + '/?campaign=' + c.name)
  const details = p.locator('.inspector')
  await details.getByText('Set model in Configure.').waitFor()
  const text = await details.innerText()
  assert.match(await p.locator('.meter').getAttribute('title'), /620,000 spent of 630,000/)
  assert.match(await p.locator('.meter').innerText(), /5,000 available/)
  assert.doesNotMatch(text, /required for two turns/)
  assert.match(text, /5,000 reserved/)
  const toolkit = details.locator('.toolkit')
  assert.match(await toolkit.innerText(), /2 investigations waiting/i)
  await toolkit.locator('summary').click()
  assert.match(await toolkit.innerText(), /Generation 3 · go@1.27.5/)
  assert.match(await toolkit.innerText(), /Retry when build capacity is available/)
  await toolkit.locator('summary').click()
  assert.match(text, /Waiting for dependencies/)
  assert.match(text, /Draining/)
  assert.match(text, /#42 Review inputs/)
  assert.doesNotMatch(text, /150,000 tokens/)
  assert.doesNotMatch(text, /1,000,000/)
  assert.doesNotMatch(text, /Use Change budget to add at least/)
  assert.equal(await details.getByText('Compare .arc with main').count(), 0)
  await details.getByText('Diagnostics', { exact: true }).click()
  await details.getByText(/Registered .*main aaaaaaaa/).waitFor()
  assert.equal(await details.getByText(/Review changes/).count(), 0)
  c.config.objective = 'New objective from dashboard refresh'
  await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await p.locator('.goal').getByText(c.config.objective).waitFor()
  await p.waitForTimeout(500)
  assert.equal(checks, 1)
  ahead = false
  await p.reload()
  await details.getByText('.arc/example.py').waitFor()
  assert.equal(
    await details.getByRole('link', { name: /Review changes/ }).getAttribute('href'),
    'https://github.com/' + c.repository + '/compare/' + c.package + '...' + 'a'.repeat(40),
  )
  assert.equal(checks, 2)
  await p.locator('.meter').click()
  const budget = p.locator('input[name=budget]')
  assert.equal(await budget.inputValue(), '630000')
  assert.equal(await budget.getAttribute('max'), null)
  assert.doesNotMatch(await p.locator('#context').innerText(), /1,000,000|allowance review/)
  await budget.fill('1200000')
  const sent = p.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/api'))
  await p.locator('#confirm').click()
  assert.equal((await sent).postDataJSON().budget, 1200000)
  await p.locator('#error').filter({ hasText: 'Request denied' }).waitFor()
  assert.deepEqual(fixture.state.writes, ['/api'])
})

test('routed contexts keep independent tokens and clear open edits', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const pages = []
  for (const id of ['first', 'second']) {
    const page = await browser.newPage()
    page.setDefaultTimeout(5000)
    pages.push(page)
    await page.route(fixture.url + '/', async (route) => {
      const response = await route.fetch()
      const body = (await response.text()).replace('<html ', '<html data-routed ')
      await route.fulfill({ response, body })
    })
    await page.route('**/_arc/session', (route) =>
      route.fulfill({
        json: { id, csrf: id, admin: id === 'first', expires: new Date(Date.now() + 60000) },
      }),
    )
    await page.route('**/_arc/logout', (route) => {
      assert.equal(route.request().headers()['x-arc-csrf'], id)
      return route.fulfill({ status: 204 })
    })
    await page.route('**/codex/*', (route) => {
      const req = route.request()
      const action = new URL(req.url()).pathname.split('/').pop()
      assert.equal(req.headers()['x-arc-csrf'], id)
      if (action === 'status')
        return route.fulfill({ json: { state: 'disconnected', available: id === 'first' } })
      assert.equal(req.method(), 'POST')
      if (action === 'connect') return route.fulfill({ status: 202, json: { handle: 'opaque' } })
      assert.deepEqual(req.postDataJSON(), { handle: 'opaque' })
      return route.fulfill({
        json:
          action === 'progress'
            ? { state: 'connecting', url: 'https://example.invalid/', code: 'DEMO-0000' }
            : { state: 'cancelling' },
      })
    })
    if (id === 'second') {
      fixture.state.api.repositories = []
      await page.route('**/_arc/session', (route) =>
        route.fulfill({
          json: {
            id,
            csrf: id,
            github: true,
            githubApp: 'example-code',
            expires: new Date(Date.now() + 60000),
          },
        }),
      )
      await page.route('**/_arc/github/status', (route) =>
        route.fulfill({ json: { state: 'missing', projects: [] } }),
      )
    }
    await page.goto(fixture.url)
    await page.getByText('Log out · ' + id).waitFor()
    const admin = page.locator('header a[href="/_arc/admin"]')
    assert.equal(await admin.count(), id === 'first' ? 1 : 0)
    if (id === 'first') assert.ok(await admin.isVisible())
  }
  assert.ok(await pages[1].getByText('Connect Codex').isDisabled())
  await pages[0].locator('#add').click()
  await pages[0].locator('#editor').getByText('Connect Codex').click()
  await pages[0].locator('#editor').getByText('DEMO-0000').waitFor()
  assert.equal(
    await pages[0].locator('#editor').getByText('Open device login').getAttribute('href'),
    'https://example.invalid/',
  )
  await pages[0].evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (text) => {
          window.copied = text
        },
      },
    })
  })
  const badge = pages[0].locator('#codex-connection strong')
  const colours = await badge.evaluate((el) => {
    const original = el.dataset.state
    const result = [
      'disconnected',
      'connecting',
      'connected',
      'checking',
      'pending',
      'disconnecting',
      'cancelling',
      'error',
    ].map((state) => {
      el.dataset.state = state
      return [getComputedStyle(el).color, getComputedStyle(el, '::before').backgroundColor]
    })
    el.dataset.state = original
    return result
  })
  assert.equal(new Set(colours.map(([text]) => text)).size, 8)
  for (const [text, dot] of colours) assert.equal(text, dot)
  assert.equal(colours[2][0], 'rgb(115, 226, 158)')
  const copyCode = pages[0].getByRole('button', { name: 'Copy device code' })
  await copyCode.click()
  await pages[0].getByText('Copied!').waitFor()
  assert.equal(await pages[0].evaluate(() => window.copied), 'DEMO-0000')
  await pages[0].getByText('Copied!').waitFor({ state: 'hidden' })
  await pages[0].evaluate(() => {
    navigator.clipboard.writeText = async () => {
      throw new Error('blocked')
    }
  })
  await copyCode.press('Enter')
  await pages[0].getByText(/Clipboard blocked/).waitFor()
  assert.equal(await pages[0].evaluate(() => window.getSelection().toString()), 'DEMO-0000')
  await pages[0].keyboard.press('Escape')
  await pages[0].locator('#codex-home').getByText('DEMO-0000').waitFor()
  await pages[0].route('**/codex/cancel', (route) => route.fulfill({ status: 409 }))
  await pages[0].route(
    '**/codex/status',
    (route) => route.fulfill({ json: { state: 'error', available: true } }),
    { times: 1 },
  )
  await pages[0].route('**/codex/probe', (route) => {
    assert.deepEqual(route.request().postDataJSON(), {})
    return route.fulfill({ status: 202, json: { state: 'checking', available: false } })
  })
  await pages[0].getByText('Cancel login').click()
  await pages[0].getByText('Check status').click()
  await pages[0].getByText('Codex · checking').waitFor()
  await pages[0].getByText('Connect Codex').waitFor()
  assert.equal(await pages[0].getByText('DEMO-0000').count(), 0)
  await pages[0].getByText('Log out · first').click()
  await pages[0].getByText('Sign in to ARC').waitFor()
  await pages[1].locator('#add').click()
  await pages[1].getByText(/Choose repositories on GitHub to grant/).waitFor()
  const objective = pages[1].locator('#editor textarea[name="objective"]')
  await objective.fill('unsaved')
  const picker = pages[1].locator('#repo-picker')
  await pages[1].route('**/_arc/github/status', (route) =>
    route.fulfill({
      json: {
        state: 'ready',
        login: 'demo',
        projects: ['demo/private'],
        ids: { 'demo/private': '77' },
      },
    }),
  )
  const auto = pages[1].waitForRequest(
    (r) => r.url().endsWith('/_arc/github/status') && r.headers()['x-arc-refresh'] === '1',
  )
  await auto
  await pages[1].getByText(/Accepted changes go to arc\/research/).waitFor()
  const freshRequest = pages[1].waitForRequest(
    (r) => r.url().endsWith('/_arc/github/status') && r.headers()['x-arc-refresh'] === '1',
  )
  assert.equal(await pages[1].getByRole('button', { name: 'Refresh repositories' }).count(), 0)
  await pages[1].evaluate(() => window.dispatchEvent(new Event('focus')))
  await freshRequest
  assert.equal(await picker.inputValue(), 'demo/private')
  assert.equal(await picker.evaluate((s) => s.checkValidity()), true)
  assert.equal(await pages[1].locator('input[name=name]').inputValue(), 'private')
  assert.ok(await pages[1].locator('input[name=package]').isHidden())
  assert.equal(await objective.inputValue(), 'unsaved')
  await pages[1].route('**/api*', (route) =>
    route.request().method() === 'POST'
      ? route.fulfill({ status: 409, json: { error: 'Retry selection' } })
      : route.fallback(),
  )
  const posted = pages[1].waitForRequest(
    (r) => r.method() === 'POST' && new URL(r.url()).pathname === '/api',
  )
  await pages[1].locator('#confirm').click()
  const creation = await posted
  assert.equal(creation.headers()['x-arc-project'], 'demo/private')
  assert.equal(creation.headers()['x-arc-repository-id'], '77')
  assert.equal(creation.postDataJSON().auto_discovery, true)
  assert.equal(creation.postDataJSON().github_id, '77')
  assert.equal(creation.postDataJSON().concurrency, 'auto')
  assert.equal(creation.postDataJSON().package, undefined)
  await pages[1].getByText('Retry selection').waitFor()
  const wizard = pages[1]
  await wizard.route('**/api*', (route) => {
    if (
      route.request().method() !== 'POST' ||
      route.request().postDataJSON().action !== 'preview-knowledge'
    )
      return route.fallback()
    assert.deepEqual(route.request().postDataJSON().discovery, {
      paths: ['README.md'],
      commits: 20,
    })
    return route.fulfill({
      json: {
        digest: 'a'.repeat(64),
        skipped: 0,
        truncated: 0,
        items: [
          {
            subject: 'README.md',
            claim: '<b>Older result</b>',
            origin: { commit: 'b'.repeat(40), path: 'README.md', offset: 0 },
          },
        ],
      },
    })
  })
  await wizard.selectOption('#historyMode', 'import')
  await wizard.fill('#historyPaths', 'README.md')
  await wizard.click('#historyPreview')
  await wizard.getByText('<b>Older result</b>').waitFor({ timeout: 5000 })
  await wizard.click('#confirm')
  await wizard.getByText(/Preview and approve/).waitFor({ timeout: 5000 })
  await wizard.check('#historyApprove')
  const imported = wizard.waitForRequest(
    (r) => r.method() === 'POST' && new URL(r.url()).pathname === '/api',
    { timeout: 5000 },
  )
  await wizard.click('#confirm')
  const payload = (await imported).postDataJSON()
  assert.equal(payload.action, 'create-with-knowledge')
  assert.equal(payload.discovery_digest, 'a'.repeat(64))
  await wizard.fill('#historyPaths', 'docs/other.md')
  assert.equal(await wizard.locator('#historyReview').isHidden(), true)
  fixture.state.api.repositories = [{ name: 'approved', repository: 'demo/private' }]
  await pages[1].evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  // The same path is now a different enrollment. Do not transfer its draft.
  await pages[1].getByText(/Repository access changed/).waitFor()
  await picker.selectOption('approved')
  await pages[1].getByText('Ready for campaign setup.').waitFor()
  assert.equal(await picker.inputValue(), 'approved')
  assert.equal(await picker.evaluate((s) => s.checkValidity()), true)
  assert.equal(await objective.inputValue(), '')
  assert.equal(
    await pages[1].locator('#repo-connect').getAttribute('href'),
    'https://github.com/apps/example-code/installations/new',
  )
  await pages[1].locator('#editor textarea[name="objective"]').fill('unsaved')
  await pages[1].route('**/_arc/session', (route) => route.fulfill({ status: 401 }), { times: 1 })
  await pages[1].route('**/api*', (route) => route.fulfill({ status: 401 }))
  await pages[1].getByText('Sign in to ARC').waitFor({ timeout: 20000 })
  assert.equal(await pages[1].locator('#editor').count(), 0)
  assert.equal(await pages[1].getByText('unsaved').count(), 0)
  await pages[1].route('**/_arc/session', (route) => route.fulfill({ status: 401 }), { times: 1 })
  await pages[1].getByText('View draft after signing in').click()
  await pages[1].getByText(/Finish signing in/).waitFor()
  await pages[1].evaluate(() => window.dispatchEvent(new Event('focus')))
  await pages[1].getByText('objective — unsaved', { exact: false }).waitFor()
  assert.equal(await pages[1].locator('form').count(), 0)
})

test('campaign picker retains the draft and limits selection to enrolled repositories', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(6000)
  const { api } = fixture.state
  api.repositories = []
  api.githubApp = 'example-code'
  await p.goto(fixture.url)
  await p.locator('#add').click()
  const picker = p.locator('#repo-picker')
  await picker.waitFor()
  assert.equal(await picker.evaluate((s) => s.checkValidity()), false)
  assert.equal(
    await p.locator('#repo-connect').getAttribute('href'),
    'https://github.com/apps/example-code/installations/new',
  )
  assert.equal(
    await p.locator('#repo-setup a').last().getAttribute('href'),
    'https://github.com/new',
  )
  const objective = p.locator('#controls textarea[name=objective]')
  await objective.fill('Preserve this draft')
  api.repositories = [{ name: 'demo', repository: 'example/project' }]
  await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await picker.selectOption('demo')
  assert.equal(await p.locator('#controls input[name=name]').inputValue(), 'demo')
  assert.equal(await p.locator('#controls input[name=repository]').inputValue(), 'example/project')
  assert.equal(await objective.inputValue(), 'Preserve this draft')
  const editor = p.locator('#editor')
  const box = await editor.boundingBox()
  await p.mouse.click(box.x + 5, box.y + 10)
  assert.ok(await editor.isVisible())
  await p.mouse.click(3, 100)
  await editor.waitFor({ state: 'hidden' })
  await p.locator('#add').click()
  await p.keyboard.press('Escape')
  await editor.waitFor({ state: 'hidden' })
})

test('two tabs revalidate rotated cookies without losing the active draft or following a different account', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const ctx = await browser.newContext()
  const first = await ctx.newPage()
  const second = await ctx.newPage()
  let csrf = 'initial',
    id = 'personal',
    writes = 0
  const reads = []
  await ctx.route(fixture.url + '/', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      body: (await response.text()).replace('<html ', '<html data-routed '),
    })
  })
  await ctx.route('**/_arc/session', (route) =>
    route.fulfill({ json: { id, csrf, expires: new Date(Date.now() + 60000) } }),
  )
  await ctx.route('**/api*', (route) => {
    const sent = route.request().headers()['x-arc-csrf']
    if (route.request().frame().page() === first) reads.push(sent)
    return sent === csrf ? route.continue() : route.fulfill({ status: 403 })
  })
  await ctx.route('**/_arc/logout', (route) => {
    writes++
    return route.fulfill({ status: 403 })
  })
  await first.goto(fixture.url)
  await first.getByText('Log out · personal').waitFor()
  await first.locator('#add').click()
  const objective = first.locator('#editor textarea[name="objective"]')
  await objective.fill('draft across tabs')
  csrf = 'rotated'
  await second.goto(fixture.url)
  await second.getByText('Log out · personal').waitFor()
  await first.bringToFront()
  await first.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await first.waitForResponse((r) => new URL(r.url()).pathname === '/api' && r.status() === 200, {
    timeout: 12000,
  })
  assert.ok(reads.includes('rotated'))
  assert.equal(await objective.inputValue(), 'draft across tabs')
  await first.evaluate(() =>
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })),
  )
  await objective.waitFor()
  assert.equal(await objective.inputValue(), 'draft across tabs')
  csrf = 'rotated-again'
  second.on('dialog', (d) => d.dismiss())
  await second.bringToFront()
  await second.getByText('Log out · personal').click()
  await second.waitForTimeout(350)
  assert.equal(writes, 1)
  id = 'another'
  csrf = 'other-account'
  await first.bringToFront()
  await first.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await first.getByText('Sign in to ARC').waitFor({ timeout: 12000 })
  assert.equal(await first.locator('#editor').count(), 0)
  assert.equal(await first.getByText('View draft after signing in').count(), 0)
})

test('campaigns configure checks, start once and cancel queued work', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(5000)
  const c = fixture.state.api.campaigns[3]
  Object.assign(c, {
    approved: null,
    desired: 'paused',
    activity: 'paused',
    eligible: true,
    github_project: { id: '77', head: 'a'.repeat(40) },
    checks_editable: true,
    execution_policy: {
      policy_version: 1,
      concurrency: 'auto',
      measurements: 4,
      methodology_turns: 2,
      paths: ['**'],
      branch: 'arc/research',
      resources: { cpu_milli: 4000, memory_mib: 8192, deadline: 7200 },
    },
  })
  await p.route('**/api*', (route) =>
    route.request().method() === 'POST' ? route.fulfill({ json: {} }) : route.continue(),
  )
  const post = () =>
    p.waitForRequest((r) => r.method() === 'POST' && new URL(r.url()).pathname === '/api')
  const button = (name) => p.getByRole('button', { name, exact: true })
  await p.goto(fixture.url + '/?campaign=' + c.name)
  await p.getByText('Research settings · v1').click()
  await p.getByText('Measurements per approval · 4').waitFor()
  await p.getByText('Concurrent turns · Auto').waitFor()
  await button('Discover repository').click()
  const discovery = post()
  await p.locator('#confirm').click()
  assert.equal((await discovery).postDataJSON().action, 'discover')
  await p.locator('#editor').waitFor({ state: 'hidden' })
  await button('Configure').click()
  assert.ok(await p.locator('#editable-paths').isHidden())
  await p.getByText(/ARC loads the files each task needs/).waitFor()
  await button('Add check').click()
  await p.getByLabel('File path', { exact: true }).fill('result.json')
  await p.getByLabel('Expected text or JSON').fill('done')
  const config = post()
  await p.locator('#confirm').click()
  assert.equal((await config).postDataJSON().paths, undefined)
  assert.deepEqual((await config).postDataJSON().checks, [
    { path: 'result.json', test: 'contains', value: 'done' },
  ])
  await p.locator('#editor').waitFor({ state: 'hidden' })
  const start = post()
  await button('Start').click()
  assert.equal((await start).postDataJSON().action, 'approve')
  assert.ok(await p.locator('#editor').isHidden())
  c.activity = 'queued'
  c.recovery = {
    state: 'waiting',
    auto_resume: true,
    incidents: [
      {
        id: 1,
        cause: 'queue',
        responsible: 'arc',
        message: 'Waiting for another writer.',
        since: '2026-01-01T00:00:00Z',
        checked: '2026-01-01T00:00:00Z',
        next_check: '2026-01-01T00:00:02Z',
      },
    ],
  }
  await p.reload()
  assert.equal(await p.locator('#campaign-restrictions').count(), 0)
  await p.getByText('Diagnostics', { exact: true }).click()
  await p.getByText('Next check 2026-01-01 00:00:02 UTC').waitFor()
  await p.getByText('ARC will continue when all checks pass.').waitFor()
  const cancel = post()
  await button('Cancel start').click()
  assert.equal((await cancel).postDataJSON().action, 'pause')
})

test('secret values stay out of campaign requests and drafts', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(6000)
  const { api } = fixture.state
  api.repositories = [{ name: 'demo', repository: 'example/project' }]
  api.githubApp = 'example-code'
  const secrets = []
  const canary = 'synthetic-canary-1337'
  const id = '00000000-1111-2222-3333-444444444444'
  await p.route('**/agent-secrets', async (route) => {
    const body = route.request().postDataJSON()
    if (body.action === 'create') {
      assert.equal(body.value, canary)
      secrets.push({ id, name: body.name, version: 1, campaigns: [] })
    }
    return route.fulfill({ json: { secrets, hosts: {} } })
  })
  await p.goto(fixture.url)
  await p.locator('#add').click()
  await p.locator('#repo-picker').selectOption('demo')
  await p.locator('#controls textarea[name=objective]').fill('test goal')
  await p.locator('#agent-environment summary').click()
  await p.locator('#manage-secrets').click()
  await p.locator('#secret-name').fill('WEATHER_API_KEY')
  await p.locator('#secret-value').fill(canary)
  assert.equal(
    await p.evaluate(() =>
      JSON.stringify([...new FormData(document.querySelector('#secret-form'))]),
    ),
    '[]',
  )
  await p.locator('#secret-save').click()
  await p.locator('#secret-list strong').waitFor()
  assert.equal(await p.locator('#secret-value').inputValue(), '')
  await p.locator('#secret-close').click()
  await p.locator('#env-options input').check()
  assert.match(await p.locator('#permission-summary').innerText(), /Public HTTPS blocked/)
  await p.locator('#env-hosts').fill('api.example.com')
  assert.doesNotMatch(await p.locator('#permission-summary').innerText(), /blocked/)
  await p.route('**/api', (route) =>
    route.request().method() === 'POST' ? route.fulfill({ json: {} }) : route.continue(),
  )
  const sent = p.waitForRequest(
    (r) => r.method() === 'POST' && new URL(r.url()).pathname === '/api',
  )
  await p.locator('#confirm').click()
  const payload = (await sent).postDataJSON()
  assert.deepEqual(payload.environment, [{ id, version: 1 }])
  assert.deepEqual(payload.hosts, ['api.example.com'])
  assert.ok(!JSON.stringify(payload).includes(canary))
})

test('resolved receipts and pending approval do not produce warnings', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(5000)
  const c = fixture.state.api.campaigns[3]
  Object.assign(c, { approved: null, unknowns: 1, waived_unknowns: 1 })
  await page.goto(fixture.url + '/?campaign=' + c.name)
  await page.getByRole('button', { name: 'Start' }).waitFor()
  assert.equal(await page.locator('#campaign-restrictions').count(), 0)
  assert.doesNotMatch(
    await page.locator('body').innerText(),
    /unknown receipt|historical waiver|unapproved/i,
  )
  await page.getByText('Diagnostics', { exact: true }).click()
  await page.getByText(/1 historical waiver/).waitFor()
  c.eligible = false
  c.waived_unknowns = 0
  c.admission = {
    issues: ['Unresolved usage receipts require review.'],
    required: 1,
    remaining: 380000,
  }
  await page.reload()
  await page
    .locator('#campaign-restrictions')
    .getByText(/reconcile the usage/)
    .waitFor()
  const id = fixture.state.api.work[0].operation
  c.blockers = [id + ' mastermind failed or exceeded reservation']
  c.admission.issues = []
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (value) => {
          window.copied = value
        },
      },
    })
  })
  await page.reload()
  await page.getByRole('button', { name: 'Copy operation ID' }).click()
  assert.equal(await page.evaluate(() => window.copied), id)
  assert.ok(!(await page.locator('#campaign-restrictions').innerText()).includes(id))
})

test('budget survives session outages and fresh sign-in without replaying a write', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(10000)
  const c = fixture.state.api.campaigns[3]
  let status = 200,
    csrf = 'first',
    writes = 0
  await p.route(fixture.url + '/**', async (route) => {
    const request = route.request()
    if (request.isNavigationRequest()) {
      const response = await route.fetch()
      return route.fulfill({
        response,
        body: (await response.text()).replace('<html ', '<html data-routed '),
      })
    }
    const url = new URL(request.url())
    if (url.pathname === '/_arc/session')
      return route.fulfill({
        status,
        json: { id: 'demo', csrf, expires: new Date(Date.now() + 60000) },
      })
    if (url.pathname === '/api' && request.method() === 'POST') writes++
    return route.continue()
  })
  await p.goto(fixture.url + '/?campaign=' + c.name)
  await p.locator('.meter').click()
  const input = p.locator('#controls [name=budget]')
  await input.fill('9000000')
  const resume = () =>
    p.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
  status = 503
  await resume()
  await p.getByText(/Reconnecting to ARC/).waitFor()
  status = 200
  await input.waitFor()
  assert.equal(await input.inputValue(), '9000000')
  await p.route('**/api*', (route) => route.fulfill({ status: 401 }), { times: 1 })
  await p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await p.waitForTimeout(500)
  assert.ok(await input.isVisible())
  status = 401
  await resume()
  await p.getByText('Sign in to ARC').waitFor()
  assert.equal(await p.locator('#editor').count(), 0)
  assert.doesNotMatch(await p.locator('body').innerText(), /9000000/)
  status = 200
  csrf = 'second'
  await p.evaluate(() => window.dispatchEvent(new Event('focus')))
  await p.getByText(/Draft restored/).waitFor()
  assert.equal(await input.inputValue(), '9000000')
  assert.equal(writes, 0)
  assert.equal(await p.evaluate(() => sessionStorage.getItem('arc.pendingBudget')), null)
})
test('repository identity partitions drafts and clears grants even after a failed inventory refresh', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const p = await browser.newPage()
  p.setDefaultTimeout(5000)
  fixture.state.api.repositories = []
  let ids = { 'org/alpha': '12', 'org/beta': '13' },
    offline = false
  await p.route(fixture.url + '/', async (route) => {
    const response = await route.fetch()
    return route.fulfill({
      response,
      body: (await response.text()).replace('<html ', '<html data-routed '),
    })
  })
  await p.route('**/_arc/session', (route) =>
    route.fulfill({
      json: {
        id: 'test',
        csrf: 'test',
        github: true,
        githubApp: 'test',
        expires: new Date(Date.now() + 90000).toISOString(),
      },
    }),
  )
  await p.route('**/_arc/github/status', (route) =>
    offline
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: { state: 'ready', login: 'test', projects: Object.keys(ids), ids } }),
  )
  await p.route('**/agent-secrets', (route) =>
    route.fulfill({
      json: { secrets: [{ id: 'abc', version: 1, name: 'EXAMPLE_KEY', campaigns: [] }], hosts: {} },
    }),
  )
  const calls = []
  await p.route('**/api', (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    const body = route.request().postDataJSON()
    if (body.action === 'chat')
      return route.fulfill({ json: { messages: [], spent: 0, status: 'Draft' } })
    calls.push(body)
    return route.fulfill({ status: 409, json: { error: 'Test stop' } })
  })
  const refresh = async () => {
    const req = p.waitForResponse('**/_arc/github/status')
    await p.evaluate(() => window.dispatchEvent(new Event('focus')))
    await req
  }
  await p.goto(fixture.url)
  const select = (repo) => p.selectOption('#repo-picker', 'org/' + repo)
  const objective = p.locator('[name=objective]')
  await p.click('#add')
  await select('alpha')
  await objective.fill('Alpha only')
  await p.click('#advanced summary')
  assert.equal(await p.isChecked('#share-model'), true)
  await p.uncheck('#share-model')
  await p.selectOption('#worker-model', 'demo')
  await p.selectOption('#analist-effort', 'high')
  await p.click('#advanced summary')
  await p.fill('[name=budget]', '100000')
  await p.click('#add-check')
  await p.fill('#check-list input', 'test.txt')
  await p.fill('#check-list textarea', 'ok')
  await p.click('#agent-environment summary')
  await p.check('#env-options input')
  await p.fill('#env-hosts', 'api.example.com')
  await p.click('#agent-environment summary')
  await p.getByText(/Agent access for org\/alpha/).waitFor()
  await p.click('#chat-launch')
  await p.fill('#draft-chat textarea', 'Still drafting')
  ids['org/gamma'] = '14'
  await refresh()
  await p.getByText(/3 connected/).waitFor({ state: 'attached' })
  assert.equal(await p.locator('#draft-chat textarea').inputValue(), 'Still drafting')
  await p.keyboard.press('Escape')
  offline = true
  await refresh()
  await p.getByText(/Repository list unavailable/).waitFor()
  assert.equal(await p.locator('#check-list input').inputValue(), 'test.txt')
  await p.click('#confirm')
  assert.equal(calls.length, 0)
  offline = false
  await refresh()
  await p.getByText(/3 connected/).waitFor()
  await select('beta')
  assert.equal(await p.isChecked('#share-model'), true)
  assert.equal(await objective.inputValue(), '')
  assert.equal(await p.locator('[name=budget]').inputValue(), '0')
  assert.equal(await p.locator('#check-list input').count(), 0)
  await objective.fill('Beta only')
  await p.click('#confirm')
  await p.getByText('Test stop').waitFor()
  assert.equal(calls[0].github_id, '13')
  assert.equal(calls[0].effort, 'medium')
  assert.equal(calls[0].agent_models, undefined)
  for (const key of ['environment', 'hosts', 'draft']) assert.equal(calls[0][key], undefined)
  await select('alpha')
  assert.equal(await objective.inputValue(), 'Alpha only')
  assert.equal(await p.locator('#check-list input').inputValue(), 'test.txt')
  await p.click('#agent-environment summary')
  assert.equal(await p.locator('#env-options input').isChecked(), false)
  assert.equal(await p.locator('#env-hosts').inputValue(), '')
  await p.keyboard.press('Escape')
  await p.click('#add')
  await select('alpha')
  assert.equal(await objective.inputValue(), 'Alpha only')
  assert.equal(await p.isChecked('#share-model'), false)
  assert.equal(await p.locator('#analist-effort').inputValue(), 'high')
  assert.equal(await p.locator('#worker-model').inputValue(), 'demo')
  let release
  const delayed = new Promise((resolve) => {
    release = resolve
  })
  await p.route(
    '**/agent-secrets',
    async (route) => {
      await delayed
      await route.fulfill({
        json: { secrets: [{ id: 'late', version: 1, name: 'OLD_KEY', campaigns: [] }], hosts: {} },
      })
    },
    { times: 1 },
  )
  const started = p.waitForRequest('**/agent-secrets')
  await p.click('#agent-environment summary')
  await started
  await select('beta')
  await p.click('#agent-environment summary')
  await p.getByText('EXAMPLE_KEY', { exact: true }).waitFor()
  const finished = p.waitForResponse('**/agent-secrets')
  release()
  await (await finished).finished()
  await p.waitForTimeout(100)
  assert.equal(await p.locator('#env-options').innerText(), 'EXAMPLE_KEY')
  await select('alpha')
  ids['org/alpha'] = '22'
  await refresh()
  await p.getByText(/Repository access changed/).waitFor()
  await select('alpha')
  assert.equal(await objective.inputValue(), '')
})

test('campaign models and effort can be shared, split, restored and shared again', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage()
  page.setDefaultTimeout(4500)
  const c = fixture.state.api.campaigns[3]
  const saved = {
    mastermind: { model: 'main-model', effort: 'medium' },
    worker: { model: 'main-model', effort: 'low' },
    analist: { model: 'main-model', effort: 'low' },
  }
  c.execution_policy = { agent_models: saved, resources: {}, paths: ['**'] }
  c.config.model = 'main-model'
  fixture.state.models = {
    models: ['main-model', 'small', 'critique'],
    efforts: {
      'main-model': ['low', 'medium', 'high'],
      small: ['low', 'medium'],
      critique: ['high', 'xhigh'],
    },
  }
  const requests = []
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.route('**/api', (route) => {
    const req = route.request()
    if (req.method() !== 'POST') return route.continue()
    const body = req.postDataJSON()
    requests.push(body)
    c.config = {
      ...c.config,
      model: body.model,
      effort: body.effort,
      agent_models: body.agent_models,
    }
    return route.fulfill({ json: {} })
  })
  const configure = async () => {
    await page.getByRole('button', { name: 'Configure', exact: true }).click()
    await page.locator('#editor').waitFor()
  }
  const save = async () => {
    await page.click('#confirm')
    await page.locator('#editor').waitFor({ state: 'hidden' })
  }
  const shared = page.locator('#share-model')
  await page.goto(fixture.url + '/?campaign=' + c.name)
  await configure()
  await page.locator('select[name=model] option[value=small]').waitFor({ state: 'attached' })
  assert.equal(await shared.isChecked(), true)
  assert.equal(await page.locator('#worker-profile').isVisible(), false)
  await page.getByText('Mastermind medium · Worker low · Analist low').waitFor()
  await save()
  assert.equal(requests[0].effort, undefined)
  await configure()
  await page.selectOption('#mastermind-effort', 'high')
  await shared.uncheck()
  assert.equal(await page.locator('#worker-effort').inputValue(), 'high')
  await page.selectOption('#worker-model', 'small')
  assert.equal(await page.locator('#worker-effort option[value=high]').count(), 0)
  await page.selectOption('#worker-effort', 'low')
  await page.selectOption('#analist-model', 'critique')
  await page.selectOption('#analist-effort', 'xhigh')
  await shared.check()
  await shared.uncheck()
  assert.equal(await page.locator('#analist-effort').inputValue(), 'xhigh')
  await save()
  const split = {
    mastermind: { model: 'main-model', effort: 'high' },
    worker: { model: 'small', effort: 'low' },
    analist: { model: 'critique', effort: 'xhigh' },
  }
  assert.deepEqual(requests[1].agent_models, split)
  assert.equal(requests[1].effort, undefined)
  await page.route('**/models', (route) => route.fulfill({ status: 503, json: {} }))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await configure()
  await page.getByText(/catalogue unavailable/).waitFor()
  assert.equal(await shared.isChecked(), false)
  assert.equal(await page.locator('#analist-model').inputValue(), 'critique')
  assert.equal(await page.locator('#worker-effort').inputValue(), 'low')
  assert.equal(await page.locator('#editor').evaluate((e) => e.scrollWidth <= e.clientWidth), true)
  await shared.check()
  assert.equal(await page.locator('select[name=model]').inputValue(), 'main-model')
  await page.selectOption('#mastermind-effort', 'medium')
  await save()
  assert.equal(requests[2].effort, 'medium')
  assert.equal(requests[2].agent_models, undefined)

  // A paused campaign with no saved model has no inherited choices to expand.
  c.config = {}
  for (const profile of Object.values(saved)) profile.model = null
  await page.reload()
  await configure()
  await shared.uncheck()
  for (const selector of ['select[name=model]', '#worker-model', '#analist-model'])
    assert.equal(await page.locator(selector).inputValue(), 'subscription-default')
  assert.equal(await page.locator('#worker-effort').inputValue(), 'medium')
  assert.deepEqual(errors, [])
})

test('a migrated mission stays unchanged until its owner chooses a draft and saves', async (t) => {
  const fixture = await serve()
  t.after(fixture.close)
  const c = fixture.state.api.campaigns[0]
  Object.assign(c, {
    desired: 'paused',
    activity: 'paused',
    agenda: { legacy: 'mission', goals: [], history: [] },
  })
  const browser = await chromium.launch()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(5000)
  await page.goto(fixture.url)
  await page.getByRole('button', { name: 'Review mission' }).click()
  const field = page.locator('[name="objective"]')
  assert.equal(await field.inputValue(), c.config.objective)
  await page.locator('#use-mission').click()
  assert.match(await field.inputValue(), /over time/)
  assert.ok((await field.inputValue()).includes(c.config.objective))
  await field.fill('My own draft')
  page.once('dialog', (d) => d.dismiss())
  await page.locator('#use-mission').click()
  assert.equal(await field.inputValue(), 'My own draft')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Review mission' }).click()
  assert.equal(await field.inputValue(), c.config.objective)
  assert.deepEqual(fixture.state.writes, [])
})

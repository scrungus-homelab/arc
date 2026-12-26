import assert from 'node:assert/strict'
import { access, mkdir, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { cpus, platform } from 'node:os'
import { chromium } from 'playwright'
import { serve, topology } from './fixture.mjs'
import { installProbe, waitDraw, measure } from './probe.mjs'

const output = fileURLToPath(new URL('./test-results/', import.meta.url))
const viewport = { width: 1920, height: 1080 }
const canvas = '#topology canvas,canvas#topology'
const choice = (name) => '[data-campaign="' + name + '"]'
const errors = []
const stats = { platform: platform(), cpu: cpus()[0].model }
const sizes = new Map([
  ['dendrite', [38, 'branch']],
  ['jev', [1, 'lineage']],
  ['marrow-jit', [100, 'branch']],
  ['talon-sched', [1000, 'dense']],
  ['kestrel-kv', [10000, 'components']],
])
const graph = (name) => topology(name, ...sizes.get(name))

async function open(browser, url, options = {}) {
  const page = await browser.newPage({
    viewport,
    timezoneId: 'UTC',
    locale: 'en-GB',
    ...options,
  })
  page.setDefaultTimeout(12000)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (/Content Security Policy|ARC graphics failure/i.test(m.text())) errors.push(m.text())
  })
  await page.route('**/*', (r) => {
    if (new URL(r.request().url()).origin === url) return r.continue()
    errors.push('Unexpected request outside fixture')
    return r.abort()
  })
  await page.addInitScript(installProbe)
  return page
}
async function idle(page) {
  await page.waitForTimeout(250)
  const before = await page.evaluate(() => probe.frames.length)
  await page.waitForTimeout(350)
  assert.equal(
    await page.evaluate(() => probe.frames.length),
    before,
    'unexpected continuous rendering',
  )
}
async function smoke(page, { url, state }) {
  const surface = page.locator(canvas).first()
  const shot = async (name, locator = surface) =>
    locator.screenshot({ path: output + name + '.png' })
  const button = (name) => page.getByRole('button', { name })
  const select = async (name, n = sizes.get(name)[0]) => {
    await page.locator(choice(name)).click()
    await waitDraw(page, n, name)
    assert.equal(await page.locator('.inspector h2').textContent(), name)
  }
  await page.goto(url)
  await page.getByRole('button', { name: 'Exploration graph', exact: true }).click()
  await waitDraw(page, 38)
  await page.evaluate(() => document.fonts.ready)
  stats.renderer = await surface.evaluate((el) => {
    const gl = el.getContext('webgl2'),
      ext = gl.getExtension('WEBGL_debug_renderer_info')
    return gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER)
  })
  assert.equal(await page.locator('[data-campaign]').count(), 5)
  assert.equal(await page.locator('#trials tr').count(), 0)
  await button(/trials and history/i).click()
  assert.equal(await page.locator('#trials tr').count(), 3)
  await page.locator('.ledger select').selectOption('')
  assert.equal(await page.locator('#trials tr').count(), 9)
  assert.match(await page.locator(choice('jev')).textContent(), /114\.8%/)
  assert.doesNotMatch(await page.locator(choice('jev')).textContent(), /unknown receipt|waived/i)
  assert.equal(await page.locator('#trials a[href^="/receipts/"]').count(), 5)
  stats.viewports = []
  for (const [width, height] of [
    [1920, 1080],
    [1440, 900],
    [1280, 800],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height })
    await page.waitForTimeout(250)
    const bounds = await page.evaluate(() => {
      const rect = (selector) => {
        const { x, y, width, height } = document.querySelector(selector).getBoundingClientRect()
        return [x, y, width, height].map(Math.round)
      }
      return {
        width: innerWidth,
        excess: document.documentElement.scrollWidth - innerWidth,
        campaign: rect('[data-campaign]'),
        inspector: rect('.inspector'),
        ledger: rect('#trials tr'),
      }
    })
    stats.viewports.push(bounds)
    await page.screenshot({
      path: output + width + '.png',
      fullPage: width < 500,
    })
    assert.equal(bounds.excess, 0, JSON.stringify(bounds))
    if (width === 1920) {
      assert.ok(Math.abs(bounds.campaign[2] - 422) < 14)
      assert.ok(Math.abs(bounds.inspector[2] - 653) < 14)
      assert.ok(Math.abs(bounds.ledger[3] - 32) <= 6)
    }
  }
  await page.setViewportSize(viewport)
  await page.locator('.ledger select').selectOption('dendrite')
  assert.equal(await page.locator('#trials tr').count(), 3)
  await page.locator('.ledger select').selectOption('')
  await button(/operator history/i).click()
  await page.locator('#audit summary').click()
  assert.match(await page.locator('#audit pre').textContent(), /running.*paused/)
  await button(/trials ledger/i).click()
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', {
      value: true,
      configurable: true,
    })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await idle(page)
  await page.evaluate(() => {
    delete document.hidden
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await button(/pause drift/i).click()
  await idle(page)
  const layouts = await page.evaluate(() => probe.jobs.length)
  const overview = page.waitForResponse((r) => new URL(r.url()).pathname === '/api')
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await (await overview).finished()
  await idle(page)
  assert.equal(await page.evaluate(() => probe.jobs.length), layouts, 'poll reset the graph')
  const still = await shot('paused')
  const play = button(/play from scratch/i)
  await play.click()
  await page.getByText(/Replaying ·/).waitFor()
  assert.ok(!still.equals(await shot('replay')), 'replay did not reveal a smaller graph')
  await button(/skip to live/i).click()
  assert.ok(still.equals(await shot('restored')), 'replay changed the paused view')
  await play.click()
  await play.waitFor({ timeout: 12000 })
  assert.ok(still.equals(await shot('finished')), 'replay did not finish on the live graph')
  await surface.press('ArrowRight')
  assert.ok(!still.equals(await shot('rotated')), 'camera did not rotate')
  await surface.press('Home')
  await button(/full.?screen/i).click()
  await page.waitForTimeout(350)
  assert.ok((await surface.boundingBox()).width > 1500)
  await shot('fullscreen', page)
  await button(/exit full.?screen/i).click()
  await page.waitForFunction(() => !document.fullscreenElement)
  await page.locator('#add').click()
  assert.ok(await page.locator('#editor input[name=name]').isVisible())
  await page.locator('#cancel').click()
  await page.getByText('More', { exact: true }).click()
  await page.locator('.campaign-footer .stop').click()
  assert.equal(await page.locator('#editor input[name=reason]').count(), 0)
  await page.locator('#cancel').click()

  await select('talon-sched')
  await shot('dense')
  await page.locator('.meter').click()
  await page.locator('#controls input[name=budget]').fill('900000')
  await page.locator('#cancel').click()
  await select('kestrel-kv')
  await shot('completed')
  await select('marrow-jit')
  await shot('branching')
  sizes.set('marrow-jit', [115, 'branch'])
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await waitDraw(page, 115, 'marrow-jit')
  await shot('growth')
  sizes.set('marrow-jit', [100, 'branch'])

  // Deliver an old campaign after the new one. Simulate a network stack
  // where abort is too late to stop already received response bytes.
  await page.evaluate(() => {
    const json = Response.prototype.json
    Response.prototype.json = async function () {
      const data = await json.call(this)
      if (data.campaign === 'jev') await new Promise((r) => (window.releaseRead = r))
      return data
    }
  })
  await page.locator(choice('jev')).click()
  await page.waitForFunction(() => window.releaseRead)
  await select('dendrite')
  await page.evaluate(() => window.releaseRead())
  await idle(page)
  assert.equal(await page.evaluate(() => probe.jobs.at(-1).campaign), 'dendrite')
  await page.reload()
  await waitDraw(page, 38)
  await page.waitForSelector('[data-campaign=dendrite][aria-pressed=true]')
  const client = await page.context().newCDPSession(page)
  async function snapshot() {
    await client.send('HeapProfiler.collectGarbage')
    return {
      heapBytes: (await client.send('Runtime.getHeapUsage')).usedSize,
      objects: await page.evaluate(() => probe.live),
    }
  }
  stats.before = await snapshot()
  for (let i = 0; i < 10; i++) {
    await select('marrow-jit')
    await select('dendrite')
  }
  stats.after20Switches = await snapshot()
  assert.deepEqual(stats.after20Switches.objects, stats.before.objects)
  await surface.evaluate((el) => {
    window.contextLoss = el.getContext('webgl2').getExtension('WEBGL_lose_context')
    window.contextLoss.loseContext()
  })
  await page.waitForFunction(() => document.querySelectorAll('canvas').length >= 2)
  const framesBeforeRestore = await page.evaluate(() => probe.frames.length)
  await page.evaluate(() => window.contextLoss.restoreContext())
  await page.waitForFunction((n) => probe.frames.length > n, framesBeforeRestore)
  await page.waitForFunction(() => document.querySelectorAll('canvas').length === 1)
  state.failed = true
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await page.waitForSelector('.inspection-host[inert]')
  state.failed = false
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await page.waitForSelector('.inspection-host:not([inert])')
  assert.equal(
    await page.locator('[aria-pressed=true][data-campaign]').getAttribute('data-campaign'),
    'dendrite',
  )
  state.graph = (campaign) => topology(campaign, 0)
  await page.locator(choice('talon-sched')).click()
  await page.getByText(/no research nodes yet/i).waitFor()
  state.graph = graph
  state.graph = (campaign) => ({ ...topology(campaign), campaign: 'wrong' })
  await page.locator(choice('dendrite')).click()
  await page.getByText(/^Topology unavailable$/i).waitFor()
  state.graph = graph
  await page.goto(url + '/?campaign=missing')
  await page.getByText(/campaign unavailable/i).waitFor()
  assert.equal(await page.locator('.inspector').count(), 0)
  await page.close()
}

async function fallback(browser, url) {
  const page = await open(browser, url, { reducedMotion: 'reduce' })
  await page.addInitScript(() => {
    // Chromium consumes native Escape outside Playwright's page key events.
    // Exercise ARC's Escape handling when the native API is unavailable.
    Element.prototype.requestFullscreen = undefined
    const get = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      return type === 'webgl2' ? null : get.call(this, type, ...args)
    }
  })
  await page.goto(url)
  await page.getByRole('button', { name: 'Exploration graph', exact: true }).click()
  await page.waitForFunction(() => probe.jobs.length)
  await page.getByRole('button', { name: /resume drift/i }).waitFor()
  await page.waitForFunction((selector) => {
    const el = document.querySelector(selector)
    return (
      new Set(
        new Uint32Array(el.getContext('2d').getImageData(0, 0, el.width, el.height).data.buffer),
      ).size > 2
    )
  }, canvas)
  await page
    .locator(canvas)
    .first()
    .screenshot({ path: output + 'fallback.png' })
  await page.getByRole('button', { name: /^fullscreen$/i }).click()
  await page.waitForSelector('#topology.full')
  await page.keyboard.press('Escape')
  await page.waitForSelector('#topology.full', { state: 'detached' })
  await page.close()
}

async function video(browser, url) {
  const viewport = { width: 1280, height: 800 }
  const page = await open(browser, url, {
    viewport,
    recordVideo: { dir: output, size: viewport },
  })
  // Keep Chromium within the recording dimensions when expanding the canvas.
  await page.addInitScript(() => {
    Element.prototype.requestFullscreen = undefined
  })
  await page.goto(url)
  await page.getByRole('button', { name: 'Exploration graph', exact: true }).click()
  await waitDraw(page, 38)
  await page.getByRole('button', { name: /full.?screen/i }).click()
  await page.waitForSelector('#topology.full')
  await page.waitForTimeout(6100)
  await page.close()
  await page.video().saveAs(output + 'drift.webm')
  await page.video().delete()
}

await access(new URL('../dist/index.html', import.meta.url))
await mkdir(output, { recursive: true })
const browser = await chromium.launch({
  args: ['--use-gl=angle', '--use-angle=swiftshader'],
})
stats.chromium = browser.version()
const fixture = await serve()
fixture.state.graph = graph
try {
  await smoke(await open(browser, fixture.url), fixture)
  await fallback(browser, fixture.url)
  if (process.argv.includes('--video')) await video(browser, fixture.url)
  if (process.argv.includes('--bench')) {
    const page = await open(browser, fixture.url)
    stats.benchmarks = []
    for (const [name, [size, shape]] of [
      ...sizes,
      ['dendrite', [1000, 'lineage']],
      ['dendrite', [1000, 'wide']],
    ]) {
      fixture.state.graph = (campaign) => topology(campaign, size, shape)
      stats.benchmarks.push({
        shape,
        ...(await measure(page, fixture.url + '/?campaign=' + name)),
      })
    }
    await page.close()
  }
  assert.deepEqual(fixture.state.writes, [])
  assert.deepEqual(errors, [])
  await writeFile(output + 'measurements.json', JSON.stringify(stats, null, 2) + '\n')
  console.log('Playwright checks passed.', output)
} finally {
  await browser.close()
  fixture.close()
  if (errors.length) console.error(errors)
}

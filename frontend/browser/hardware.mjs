// Opt-in Linux hardware comparison. No live controller, credentials or inference.
import { chromium } from 'playwright'
import { mkdir, writeFile } from 'node:fs/promises'
import assert from 'node:assert/strict'
import { serve, topology } from './fixture.mjs'
import { installProbe, measure } from './probe.mjs'

const output = new URL('./test-results/', import.meta.url)
await mkdir(output, { recursive: true })
const browser = await chromium.launch({
  args: [
    '--enable-gpu',
    '--ignore-gpu-blocklist',
    '--disable-software-rasterizer',
    '--use-gl=angle',
    '--use-angle=vulkan',
    '--enable-features=Vulkan',
    '--disable-vulkan-surface',
  ],
})
const fixture = await serve()
const report = { chromium: browser.version(), results: [] }
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } })
  page.setDefaultTimeout(10000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  await page.addInitScript(installProbe)
  await page.addInitScript(() => {
    if (!window.GPUAdapter) return
    const request = GPUAdapter.prototype.requestDevice
    GPUAdapter.prototype.requestDevice = async function (...args) {
      window.adapterInfo = [this.info.vendor, this.info.architecture, this.info.isFallbackAdapter]
      window.device = await request.apply(this, args)
      return window.device
    }
  })
  for (const renderer of ['webgl2', 'webgpu']) {
    for (const [size, shape] of [
      [38, 'branch'],
      [100, 'branch'],
      [1000, 'dense'],
      [10000, 'components'],
    ]) {
      fixture.state.graph = (name) => topology(name, size, shape)
      const result = await measure(page, fixture.url + '/?campaign=dendrite&renderer=' + renderer)
      const surface = page.locator('#topology canvas').first()
      assert.equal(await surface.getAttribute('data-renderer'), renderer)
      const adapter = await surface.evaluate((canvas) => {
        if (window.adapterInfo) return window.adapterInfo
        const gl = canvas.getContext('webgl2')
        return gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)
      })
      assert.doesNotMatch(JSON.stringify(adapter), /swiftshader|llvmpipe/i)
      report.results.push({ renderer, adapter, shape, ...result })
      console.log(renderer, size, result.interaction.fps, result.interaction.p95)
      await page.getByRole('button', { name: /pause drift/i }).click()
      await surface.press('Home')
      await surface.evaluate((c) => c.blur())
      await page.waitForTimeout(200)
      const capture = await surface.screenshot()
      assert.ok(capture.length > 8000, 'unexpected blank frame')
      await writeFile(new URL(renderer + '-' + size + '.png', output), capture)
    }
  }
  await page.evaluate(() => window.device.destroy())
  await page.waitForSelector('canvas[data-renderer=canvas]')
  await page.waitForSelector('#topology canvas + canvas')
  await page.locator('[data-campaign=jev]').click()
  await page.locator('.inspector h2').filter({ hasText: 'jev' }).waitFor()
  assert.deepEqual(errors, [])
  assert.deepEqual(fixture.state.writes, [])
  await writeFile(new URL('hardware.json', output), JSON.stringify(report, null, 2) + '\n')
} finally {
  fixture.close()
  await browser.close()
}

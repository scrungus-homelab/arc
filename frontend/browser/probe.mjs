// Runs before the production bundle. Measure the actual dashboard worker and
// WebGL calls, without adding a profiler or test hooks to the shipped UI.
export function installProbe() {
  const now = () => performance.now()
  const p = (window.probe = { frames: [], live: {}, jobs: [], longTasks: [] })
  new PerformanceObserver((list) =>
    p.longTasks.push(...list.getEntries().map((e) => e.duration)),
  ).observe({ type: 'longtask' })
  const read = Response.prototype.json
  Response.prototype.json = async function () {
    if (!this.url.includes('/topology?')) return read.call(this)
    const start = now(),
      data = await read.call(this)
    p.receiving = start
    return data
  }
  window.Worker = class extends Worker {
    postMessage(message, ...rest) {
      const start = now()
      const ingest = start - p.receiving
      const complete = ({ data }) => {
        if (data.sequence !== message.sequence || data.campaign !== message.campaign) return
        this.removeEventListener('message', complete, true)
        p.jobs.push({
          campaign: data.campaign,
          n: data.layout.nodes.length,
          read: ingest,
          worker: now() - start,
          done: now(),
        })
      }
      this.addEventListener('message', complete, true)
      return super.postMessage(message, ...rest)
    }
  }
  if (window.GPUQueue) {
    const submit = GPUQueue.prototype.submit
    GPUQueue.prototype.submit = function (...args) {
      submit.apply(this, args)
      p.frames.push(now())
    }
  }
  const gl = WebGL2RenderingContext.prototype
  const draw = gl.drawArrays
  gl.drawArrays = function (...args) {
    draw.apply(this, args)
    // ARC submits its final full-screen ASCII pass to the default framebuffer.
    p.frames.push(now())
  }
  for (const type of [
    'Buffer',
    'Texture',
    'Framebuffer',
    'Renderbuffer',
    'VertexArray',
    'Program',
    'Shader',
  ]) {
    p.live[type] = 0
    for (const [prefix, delta] of [
      ['create', 1],
      ['delete', -1],
    ]) {
      const method = prefix + type,
        original = gl[method]
      gl[method] = function (...args) {
        const result = original.apply(this, args)
        if (prefix === 'create' ? result : args[0]) p.live[type] += delta
        return result
      }
    }
  }
}
export async function waitDraw(page, n, campaign = 'dendrite') {
  await page.waitForFunction(
    ({ n, campaign }) => {
      const last = probe.jobs.at(-1)
      return last?.n === n && last.campaign === campaign && probe.frames.at(-1) >= last.done
    },
    { n, campaign },
  )
}
const rounded = (n) => Math.round(n * 10) / 10
export async function measure(page, url) {
  await page.goto(url)
  const name = new URL(url).searchParams.get('campaign') || 'dendrite'
  await page.waitForFunction(
    () => probe.jobs.length && probe.frames.at(-1) >= probe.jobs.at(-1).done,
  )
  const sample = await page.evaluate(async () => {
    const { done, n, read, worker } = probe.jobs[0]
    const first = probe.frames.find((time) => time >= done)
    const start = performance.now()
    const frames = async (interactive) => {
      const idx = probe.frames.length
      const begin = performance.now()
      const canvas = document.querySelector('#topology canvas,canvas#topology')
      while (performance.now() - begin < 1500) {
        await new Promise(requestAnimationFrame)
        if (interactive) canvas.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
      }
      const times = probe.frames.slice(idx)
      return {
        fps: (1000 * times.length) / (performance.now() - begin),
        intervals: times.slice(1).map((f, i) => f - times[i]),
      }
    }
    const drift = await frames(false),
      interaction = await frames(true)
    return {
      n,
      read,
      worker,
      first,
      drift,
      interaction,
      longestTask: Math.max(0, ...probe.longTasks),
      duration: performance.now() - start,
    }
  })
  function summarize({ fps, intervals }) {
    intervals.sort((a, b) => a - b)
    const percentile = (q) =>
      intervals.length ? rounded(intervals[Math.ceil(intervals.length * q) - 1]) : null
    return { fps: rounded(fps), p50: percentile(0.5), p95: percentile(0.95) }
  }
  return {
    campaign: name,
    n: sample.n,
    ingest: rounded(sample.read),
    worker: rounded(sample.worker),
    first: rounded(sample.first),
    drift: summarize(sample.drift),
    interaction: summarize(sample.interaction),
    longestTask: rounded(sample.longestTask),
  }
}

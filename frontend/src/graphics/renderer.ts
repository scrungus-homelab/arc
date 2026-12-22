import type { Layout } from '../layout'
import { geometry, Camera, unchanged } from './geometry'
import { gpu, type Painter } from './gpu'
import { fallback } from './canvas'

export function createRenderer(canvas: HTMLCanvasElement, onMode?: (mode: string) => void) {
  const camera = new Camera()
  const events = new AbortController(),
    options = { signal: events.signal }
  let graph: Layout = { nodes: [], edges: [] }
  let samples: Float32Array = new Float32Array()
  let painter: Painter | undefined
  let overlay: HTMLCanvasElement | undefined
  let mode = 'loading'
  function setMode(value: string) {
    mode = value
    canvas.dataset.renderer = value
    onMode?.(value)
  }
  let gl: WebGL2RenderingContext | null = null
  let disposed = false,
    paused = false,
    visible = false,
    dirty = true
  let frame = 0,
    timer = 0,
    last = 0,
    hold = 0,
    drift = 0
  let drag: number | null = null,
    x = 0,
    y = 0
  let width = 0,
    height = 0,
    dpr = 1
  const oldTouch = canvas.style.touchAction
  canvas.style.touchAction = 'pan-y'
  function useCanvas() {
    painter?.dispose()
    painter = undefined
    // Once a context has been acquired the browser disallows switching its type.
    // Keep the original event surface in place while awaiting restoration.
    if ((gl || mode === 'webgpu') && !overlay) {
      overlay = document.createElement('canvas')
      overlay.setAttribute('aria-hidden', 'true')
      overlay.style.cssText = 'position:absolute;pointer-events:none'
      canvas.after(overlay)
    }
    const ctx = (overlay ?? canvas).getContext('2d')
    if (ctx) {
      painter = fallback(ctx)
      painter.upload(samples)
    }
    setMode(ctx ? 'canvas' : 'unavailable')
    resize()
  }
  function setup() {
    try {
      gl = canvas.getContext('webgl2', {
        antialias: false,
        alpha: false,
        powerPreference: 'low-power',
      })
      if (gl) {
        const next = gpu(gl)
        painter?.dispose()
        painter = next
        painter.upload(samples)
        overlay?.remove()
        overlay = undefined
        setMode('webgl2')
        invalidate()
        return
      }
    } catch (e) {
      console.warn('ARC WebGL unavailable', e)
    }
    useCanvas()
  }
  function cancel() {
    cancelAnimationFrame(frame)
    clearTimeout(timer)
    frame = timer = last = 0
  }
  function schedule() {
    if (disposed || !visible || document.hidden || !width || !height || !painter || frame || timer)
      return
    if (!dirty && (paused || drag !== null || graph.nodes.length < 2)) return
    const delay = dirty
      ? 0
      : Math.max(hold, last + (mode === 'canvas' ? 100 : 40)) - performance.now()
    if (delay > 14) {
      timer = window.setTimeout(() => {
        timer = 0
        frame = requestAnimationFrame(render)
      }, delay - 10)
    } else frame = requestAnimationFrame(render)
  }
  function invalidate() {
    dirty = true
    clearTimeout(timer)
    timer = 0
    schedule()
  }
  function resize() {
    width = canvas.clientWidth
    height = canvas.clientHeight
    dpr = Math.min(
      devicePixelRatio || 1,
      2,
      4096 / Math.max(width, height, 1),
      Math.sqrt(5000000 / Math.max(1, width * height)),
    )
    if (!width || !height) {
      cancel()
      return
    }
    const target = overlay ?? canvas
    if (overlay) {
      overlay.style.left = canvas.offsetLeft + 'px'
      overlay.style.top = canvas.offsetTop + 'px'
      overlay.style.width = width + 'px'
      overlay.style.height = height + 'px'
    }
    const w = Math.max(1, Math.round(width * dpr)),
      h = Math.max(1, Math.round(height * dpr))
    if (target.width !== w) target.width = w
    if (target.height !== h) target.height = h
    last = 0
    invalidate()
  }
  function render(now: number) {
    frame = 0
    if (disposed || !visible || document.hidden || !painter || !width || !height) return
    const dt = last ? Math.min(0.1, Math.max(0, (now - last) / 1000)) : 0
    last = now
    dirty = false
    const moving = graph.nodes.length > 1 && !paused && drag === null && now >= hold
    if (moving) {
      drift += dt
      camera.yaw += dt * 0.043
      camera.pitch += dt * 0.014 * Math.cos(drift * 0.13)
    }
    const target = overlay ?? canvas
    if (graph.nodes.length) camera.frame(graph, target.width, target.height, moving ? dt : 0)
    const ch = Math.max(6, Math.round(dpr * (width > 1100 ? 11 : 9)))
    try {
      painter.draw(camera, Math.round(ch * 0.61), ch)
    } catch (e) {
      console.warn('ARC graphics failure', e)
      if (mode === 'webgl2' || mode === 'webgpu') useCanvas()
      else {
        painter.dispose()
        painter = undefined
        setMode('unavailable')
      }
    }
    schedule()
  }
  function manual() {
    hold = performance.now() + 2400
    invalidate()
  }
  function reset() {
    drift = 0
    camera.reset()
    manual()
  }
  function zoom(delta: number) {
    camera.zoom = Math.min(6, Math.max(0.35, camera.zoom * Math.exp(delta)))
    manual()
  }
  canvas.addEventListener(
    'pointerdown',
    (e) => {
      if (e.button !== 0 || !e.isPrimary || drag !== null) return
      drag = e.pointerId
      x = e.clientX
      y = e.clientY
      canvas.setPointerCapture(drag)
      manual()
    },
    options,
  )
  canvas.addEventListener(
    'pointermove',
    (e) => {
      if (e.pointerId !== drag) return
      camera.yaw += (e.clientX - x) * 0.008
      camera.pitch = Math.max(-1.5, Math.min(1.5, camera.pitch + (e.clientY - y) * 0.008))
      x = e.clientX
      y = e.clientY
      manual()
    },
    options,
  )
  canvas.addEventListener(
    'lostpointercapture',
    (e) => {
      if (e.pointerId === drag) {
        drag = null
        manual()
      }
    },
    options,
  )
  canvas.addEventListener(
    'wheel',
    (e) => {
      if (!e.shiftKey && !e.altKey) return
      e.preventDefault()
      zoom(-Math.sign(e.deltaY || e.deltaX) * 0.12)
    },
    { ...options, passive: false },
  )
  canvas.addEventListener('dblclick', reset, options)
  canvas.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Home' || e.key === '0') reset()
      else if (e.key === '+' || e.key === '=') zoom(0.14)
      else if (e.key === '-') zoom(-0.14)
      else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        camera.yaw += e.key === 'ArrowRight' ? 0.12 : -0.12
        manual()
      } else return
      e.preventDefault()
    },
    options,
  )
  canvas.addEventListener(
    'webglcontextlost',
    (e) => {
      e.preventDefault()
      useCanvas()
    },
    options,
  )
  canvas.addEventListener('webglcontextrestored', setup, options)
  document.addEventListener(
    'visibilitychange',
    () => (document.hidden ? cancel() : invalidate()),
    options,
  )
  window.addEventListener('resize', resize, options)
  const ro = new ResizeObserver(resize)
  const io = new IntersectionObserver((entries) => {
    visible = entries[entries.length - 1].isIntersecting
    if (visible) invalidate()
    else cancel()
  })
  async function start() {
    if (navigator.gpu && new URLSearchParams(location.search).get('renderer') === 'webgpu') {
      try {
        const { webgpu } = await import('./webgpu')
        if (disposed) return
        const next = await webgpu(canvas, () => {
          if (!disposed) useCanvas()
        })
        if (disposed) {
          next.dispose()
          return
        }
        painter = next
        setMode('webgpu')
        painter.upload(samples)
        invalidate()
        return
      } catch {
        if (disposed) return
        if (mode === 'webgpu') {
          useCanvas()
          return
        }
      }
    }
    setup()
  }
  void start()
  resize()
  ro.observe(canvas)
  io.observe(canvas)
  return {
    get mode() {
      return mode
    },
    update(layout: Layout) {
      if (disposed || unchanged(graph, layout)) return
      graph = layout
      if (!graph.nodes.length) {
        drift = 0
        hold = 0
        camera.reset()
      }
      samples = geometry(graph)
      painter?.upload(samples)
      invalidate()
    },
    pause(value: boolean) {
      if (disposed || value === paused) return
      paused = value
      cancel()
      if (dirty || !paused) schedule()
    },
    dispose() {
      if (disposed) return
      disposed = true
      cancel()
      events.abort()
      ro.disconnect()
      io.disconnect()
      if (drag !== null && canvas.hasPointerCapture(drag)) canvas.releasePointerCapture(drag)
      canvas.style.touchAction = oldTouch
      painter?.dispose()
      painter = undefined
      overlay?.remove()
      graph = { nodes: [], edges: [] }
      samples = new Float32Array()
    },
  }
}

<script lang="ts">
  import { request as fetch } from './session'
  import { onMount } from 'svelte'
  import { createRenderer } from './graphics/renderer'
  import type { Graph, Layout } from './layout'
  import { fmt } from './metrics'
  let { campaign }: { campaign?: string } = $props()
  let container: HTMLElement, canvas: HTMLCanvasElement
  let renderer: ReturnType<typeof createRenderer> | undefined
  const motion = matchMedia('(prefers-reduced-motion: reduce)')
  let paused = $state(motion.matches)
  let full = $state(false)
  let backend = $state('')
  let fallback = $state(false)
  let message = $state('')
  let warning = $state('')
  let counts = $state('')
  let active = $state(0)
  let roles = $state<string[]>([])
  let partial = $state(false)
  function toggle() {
    paused = !paused
    renderer?.pause(paused)
  }
  async function fullscreen() {
    if (document.fullscreenElement) return document.exitFullscreen()
    if (full) {
      full = false
      return
    }
    try {
      await container.requestFullscreen()
    } catch {
      full = true
    }
  }
  onMount(() => {
    const change = () => {
      full = document.fullscreenElement === container
    }
    const reduce = () => {
      if (motion.matches && !paused) toggle()
    }
    motion.addEventListener('change', reduce)
    document.addEventListener('fullscreenchange', change)
    try {
      renderer = createRenderer(canvas, (mode) => {
        backend = mode
        fallback = mode === 'unavailable'
      })
      renderer.pause(paused)
    } catch {
      fallback = true
    }
    return () => {
      renderer?.dispose()
      motion.removeEventListener('change', reduce)
      document.removeEventListener('fullscreenchange', change)
    }
  })
  $effect(() => {
    const name = campaign
    counts = ''
    active = 0
    roles = []
    partial = false
    warning = ''
    renderer?.update({ nodes: [], edges: [] })
    message = name ? 'Loading topology…' : 'Select a campaign'
    if (!name) return
    let worker: Worker | undefined
    let stopped = false,
      busy = false,
      sequence = 0,
      etag = '',
      previous = ''
    let request: AbortController | undefined
    function unavailable() {
      worker?.terminate()
      worker = undefined
      fallback = true
      message = 'Rendering unavailable · inspect records in Research'
    }
    function draw(graph: Graph) {
      if (!renderer || renderer.mode === 'unavailable') {
        unavailable()
        return
      }
      try {
        if (!worker) {
          worker = new Worker(new URL('./layout.worker.ts', import.meta.url), { type: 'module' })
          worker.onerror = unavailable
          worker.onmessage = ({
            data,
          }: {
            data: { sequence: number; campaign: string; layout: Layout }
          }) => {
            if (stopped || data.sequence !== sequence || data.campaign !== name) return
            try {
              renderer?.update(data.layout)
              message = ''
            } catch {
              unavailable()
            }
          }
        }
        worker.postMessage({ campaign: name, sequence, graph })
      } catch {
        unavailable()
      }
    }
    async function read() {
      if (stopped || busy || document.hidden || container.closest('[hidden]')) return
      busy = true
      request = new AbortController()
      const timer = setTimeout(() => request?.abort(), 20000)
      try {
        const r = await fetch('/topology?' + new URLSearchParams({ campaign: name! }), {
          signal: request.signal,
          headers: etag ? { 'If-None-Match': etag } : {},
        })
        if (stopped) return
        if (r.status === 304 && etag) {
          warning = ''
          return
        }
        if (!r.ok) throw Error()
        const graph: Graph & {
          campaign: string
          version: number
          truncated?: boolean
          roles?: string[]
        } = await r.json()
        const text = r.headers.get('ETag') || JSON.stringify(graph)
        if (stopped) return
        if (text === previous && previous) {
          warning = ''
          return
        }
        if (
          graph.version !== 1 ||
          graph.campaign !== name ||
          !Array.isArray(graph.nodes) ||
          !Array.isArray(graph.edges)
        )
          throw Error()
        warning = ''
        previous = text
        etag = r.headers.get('ETag') ?? ''
        sequence++
        counts = fmt(graph.nodes.length) + ' nodes · ' + fmt(graph.edges.length) + ' edges'
        roles = graph.roles ?? []
        active = graph.nodes.filter((n) => n.active).length
        partial = !!graph.truncated
        if (!graph.nodes.length) {
          renderer?.update({ nodes: [], edges: [] })
          message = 'No research nodes yet'
        } else draw(graph)
      } catch {
        if (!stopped) {
          if (previous) warning = 'Topology stale'
          else message = 'Topology unavailable'
        }
      } finally {
        clearTimeout(timer)
        busy = false
      }
    }
    read()
    const id = setInterval(read, 10000)
    document.addEventListener('visibilitychange', read)
    return () => {
      stopped = true
      request?.abort()
      worker?.terminate()
      clearInterval(id)
      document.removeEventListener('visibilitychange', read)
    }
  })
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === 'Escape' && !document.fullscreenElement) full = false
  }}
/>
<section id="topology" bind:this={container} class={{ full }} aria-label="Exploration topology">
  <div class="graphbar">
    <h2>Exploration topology</h2>
    <span title={campaign}>{campaign ?? '—'} {counts ? ':: ' + counts : ''}</span>
    <button onclick={toggle} disabled={fallback}>{paused ? 'Resume drift' : 'Pause drift'}</button>
    <button aria-label={full ? 'Exit fullscreen' : 'Fullscreen'} onclick={fullscreen}>
      <svg
        width="12"
        height="12"
        viewBox="0 0 12 12"
        fill="none"
        stroke="currentColor"
        aria-hidden="true"
      >
        <path d="M1 4V1H4M8 1H11V4M11 8V11H8M4 11H1V8" />
      </svg>
    </button>
  </div>
  <div class="surface">
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (The camera has keyboard controls.) -->
    <canvas
      bind:this={canvas}
      aria-label="Rotate with left and right arrows, zoom with plus and minus, reset with Home"
      tabindex="0"
      title="Drag to rotate · Shift + scroll to zoom · Double-click to reset"
    ></canvas>
    {#if message}<div class="message">{message}</div>{/if}
  </div>
  <footer>
    <span><b>@</b> active　# hub　o node　. : / path</span><span role="status">
      {backend === 'webgl2' ? 'WebGL2 · ' : backend === 'canvas' ? 'Canvas · ' : ''}{warning}
      {partial ? 'Partial graph · ' : ''}{roles.length
        ? roles.join(' · ')
        : counts
          ? fmt(active) + ' active'
          : ''}
    </span>
  </footer>
</section>

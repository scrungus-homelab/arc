<script lang="ts">
  import Connection from './Connection.svelte'
  import { owner } from './session'
  import { request as fetch } from './session'
  import { mount, onMount, unmount } from 'svelte'
  import Inspector from './Inspector.svelte'
  import Topology from './Topology.svelte'
  import Header from './Header.svelte'
  import Ledger from './Ledger.svelte'
  import { edit, initialize, openResearch, setOverview } from './operations.js'
  import type { Overview, Page } from './types'
  import { fmt, usage, rehearsal, status } from './metrics'
  let data = $state.raw<Overview>()
  let stale = $state(false)
  let include = $state(localStorage.getItem('arc.rehearsals') === 'show')
  const bookmark = () => new URL(location.href).searchParams.get('campaign')
  let choice = $state(bookmark())
  let current = $state('')
  let visible = $derived(
    (data?.campaigns ?? [])
      .filter((c) => include || !rehearsal(c) || c.name === choice)
      .sort((a, b) => b.mode.localeCompare(a.mode)),
  )
  let selected = $derived(
    visible.find((c) => c.name === (choice ?? current)) ??
      (choice === null ? visible[0] : undefined),
  )
  $effect(() => {
    if (selected) current = selected.name
  })
  function select(name: string) {
    const url = new URL(location.href)
    if (name) url.searchParams.set('campaign', name)
    else url.searchParams.delete('campaign')
    history.pushState(null, '', url)
    choice = name || null
  }
  const pages = $state<Record<Page, string[]>>({ work: [], audit: [] })
  let controller: AbortController | undefined
  let polling = $state(false)
  async function refresh(next: Record<Page, string[]> = pages) {
    controller?.abort()
    const controllerForRequest = new AbortController()
    controller = controllerForRequest
    const { signal } = controller
    polling = true
    const timer = setTimeout(() => controllerForRequest.abort(), 20000)
    try {
      const query = new URLSearchParams()
      for (const page of ['work', 'audit'] as const)
        if (next[page].length) query.set(page, next[page].at(-1)!)
      const r = await fetch(query.size ? '/api?' + query : '/api', { signal })
      if (!r.ok) throw Error()
      const snapshot: Overview = await r.json()
      if (controller !== controllerForRequest) return
      if (
        !Array.isArray(snapshot.campaigns) ||
        !Array.isArray(snapshot.work) ||
        !Array.isArray(snapshot.audit)
      )
        throw Error()
      setOverview(snapshot)
      data = snapshot
      pages.work = next.work
      pages.audit = next.audit
      stale = false
    } catch {
      if (controller === controllerForRequest) {
        stale = true
        setOverview(null)
      }
    } finally {
      clearTimeout(timer)
      if (controller === controllerForRequest) polling = false
    }
  }
  function move(key: Page, cursor?: string) {
    refresh({ ...pages, [key]: cursor ? [...pages[key], cursor] : pages[key].slice(0, -1) })
  }
  onMount(() => {
    if (!owner) return
    const host = document.createElement('div')
    host.id = 'codex-connection'
    document.getElementById('codex-home')!.append(host)
    const component = mount(Connection, { target: host })
    return () => {
      void unmount(component)
      host.remove()
    }
  })
  onMount(() => {
    initialize(() => refresh())
    refresh()
    const tick = () => {
      if (!document.hidden && !polling) refresh()
    }
    const id = setInterval(tick, 5000)
    document.addEventListener('visibilitychange', tick)
    return () => {
      controller?.abort()
      clearInterval(id)
      document.removeEventListener('visibilitychange', tick)
    }
  })
</script>

<svelte:window
  onpopstate={() => {
    choice = bookmark()
    current = ''
  }}
/>
<div class="dashboard">
  <Header {data} {stale} refresh={() => refresh()} create={() => edit('create')} />
  <div id="codex-home"></div>
  <main class="workspace">
    <section class="campaigns" aria-label="Campaigns">
      <div class="strip">
        <h1>Campaigns ({visible.length})</h1>
        {#if data?.campaigns.some(rehearsal)}
          <label>
            <input
              type="checkbox"
              checked={include}
              onchange={(e) => {
                include = e.currentTarget.checked
                localStorage.setItem('arc.rehearsals', include ? 'show' : 'hide')
                if (!include && selected && rehearsal(selected)) select('')
              }}
            /> Completed rehearsals
          </label>
        {:else}<span>
            {visible.filter((c) => status(c) === 'running').length} running · {visible.filter((c) =>
              ['blocked', 'needs attention'].includes(status(c)),
            ).length} blocked
          </span>{/if}
      </div>
      <div class="choices">
        {#each visible as c (c.name)}
          {const b = $derived(usage(c))}
          {const state = $derived(status(c))}
          <button
            class="choice"
            data-campaign={c.name}
            data-status={state}
            aria-pressed={selected?.name === c.name}
            onclick={() => select(c.name)}
          >
            <span class="identity"><i></i><b title={c.name}>{c.name}</b><em>{state}</em></span>
            <span class="repo" title={c.repository + ' · ' + c.package}>
              {c.repository} · {c.package?.slice(0, 10) ||
                (c.github_project ? 'Empty start' : 'Unbound')}
            </span>
            <span class="objective">{c.config.objective || 'Objective pending review'}</span>
            <span class={{ amount: true, over: b.excess > 0, near: (b.ratio ?? 0) >= 0.9 }}>
              <span>{b.warning}</span><span>
                {fmt(c.spent)} / {fmt(b.limit)}
                {c.mode === 'fixture' || c.synthetic ? 'units' : ''}
                {b.label ? '(' + b.label + ')' : ''}
              </span>
            </span>
            <span class={{ segments: true, over: b.excess > 0 }} aria-hidden="true">
              {#each Array(10) as _, i}<i
                  class={{ filled: i < b.segments, tip: i === b.segments - 1 }}
                ></i>{/each}
            </span>
            {#if c.unknowns || c.waived_unknowns || (c.ceiling != null && c.ceiling < c.budget)}<span
                class="exceptions"
              >
                {c.unknowns
                  ? fmt(c.unknowns) + ' unknown receipt' + (c.unknowns === 1 ? ' ' : 's ')
                  : ''}{c.waived_unknowns ? fmt(c.waived_unknowns) + ' waived ' : ''}{c.ceiling !=
                  null && c.ceiling < c.budget
                  ? 'Reviewed limit applies'
                  : ''}
              </span>{/if}
          </button>
        {:else}<p class="empty">
            {data ? 'No visible campaigns' : stale ? 'Unavailable' : 'Loading campaigns…'}
          </p>{/each}
      </div>
    </section>
    <Topology campaign={selected?.name} />
    {#if selected && data}
      <div class="inspection-host" inert={stale}>
        <Inspector
          campaign={selected}
          fixtures={data.fixtures}
          gpu={data.gpu ?? []}
          onedit={edit}
          onresearch={openResearch}
        />
      </div>
    {:else}<div class="empty">
        {choice ? 'Campaign unavailable · ' + choice : 'No campaign selected'}
      </div>{/if}
  </main>
  {#if data}<Ledger {data} {pages} {move} {polling} {visible} />{/if}
</div>

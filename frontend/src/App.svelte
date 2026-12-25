<script lang="ts">
  import Connection from './Connection.svelte'
  import { owner, request as fetch } from './session'
  import { mount, onMount, unmount } from 'svelte'
  import CampaignOverview from './CampaignOverview.svelte'
  import Inspector from './Inspector.svelte'
  import Topology from './Topology.svelte'
  import Header from './Header.svelte'
  import Ledger from './Ledger.svelte'
  import { edit, initialize, openResearch, restoreResearch, setOverview } from './operations.js'
  import type { Overview, Page } from './types'
  import { fmt, usage, rehearsal, status } from './metrics'
  let data = $state.raw<Overview>()
  let stale = $state(false)
  let include = $state(localStorage.getItem('arc.rehearsals') === 'show')
  const bookmark = () => new URL(location.href).searchParams.get('campaign')
  let choice = $state(bookmark())
  let current = $state('')
  const graphView = () => new URL(location.href).searchParams.get('view') === 'graph'
  let graph = $state(graphView())
  function choosePanel(value: boolean) {
    if (graph === value) return
    const url = new URL(location.href)
    if (selected) url.searchParams.set('campaign', selected.name)
    if (value) url.searchParams.set('view', 'graph')
    else url.searchParams.delete('view')
    history.pushState(null, '', url)
    graph = value
  }
  let showLedger = $state(false)
  let visible = $derived(
    (data?.campaigns ?? [])
      .filter((c) => include || !rehearsal(c) || c.name === choice)
      .sort((a, b) => b.mode.localeCompare(a.mode)),
  )
  let selected = $derived(
    visible.find((c) => c.name === (choice ?? current)) ??
      (choice === null ? visible[0] : undefined),
  )
  // The dashboard replaces campaign objects every poll. Keep the graph worker
  // and camera alive until the selected campaign itself changes.
  let graphCampaign = $derived(selected?.name)
  $effect(() => {
    if (selected) current = selected.name
  })
  function select(name: string) {
    const url = new URL(location.href)
    if (!graph) url.searchParams.delete('view')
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
      if (!data) restoreResearch(snapshot)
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
    initialize(
      () => refresh(),
      (name: string) => {
        graph = false
        select(name)
      },
    )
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
    graph = graphView()
    if (data) restoreResearch(data)
    current = ''
  }}
/>
<div class="dashboard">
  <Header {data} {stale} refresh={() => refresh()} create={() => edit('create')} />
  <div id="codex-home"></div>
  {#if data && !data.campaigns.length}
    <main class="welcome">
      <span>Getting started</span>
      <h2>Start your first research campaign</h2>
      <p>
        Choose a repository, describe the result you want and decide how ARC will measure it. Chat
        can help you draft the objective and evaluator.
      </p>
      <button disabled={stale} onclick={() => edit('create')}>Choose a repository →</button>
      <small>Research begins only when you select Start. Setup chat uses your token budget.</small>
    </main>
  {:else}
    <main class={{ workspace: true, expanded: !showLedger && !data?.work.length }}>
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
              {visible.filter((c) => status(c) === 'running').length} running · {visible.filter(
                (c) => ['blocked', 'needs attention'].includes(status(c)),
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
            </button>
          {:else}<p class="empty">
              {data ? 'No visible campaigns' : stale ? 'Unavailable' : 'Loading campaigns…'}
            </p>{/each}
        </div>
      </section>
      <section class="center" aria-label="Campaign activity" inert={stale}>
        {#if selected && data}
          <div class="strip modes">
            <button aria-pressed={!graph} onclick={() => choosePanel(false)}>Overview</button>
            <button aria-pressed={graph} onclick={() => choosePanel(true)}>
              Exploration graph
            </button>
          </div>
          {#if graph}
            <Topology campaign={graphCampaign} />
          {:else}
            {#key selected.name}
              <CampaignOverview
                campaign={selected}
                {data}
                {edit}
                chat={() => openResearch(selected, true)}
              />
            {/key}
          {/if}
        {/if}
      </section>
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
    {#if data && (data.work.length || showLedger || pages.work.length)}
      <Ledger {data} {pages} {move} {polling} {visible} />
    {:else if data?.audit.length}
      <button class="show-log" onclick={() => (showLedger = true)}>View operator history</button>
    {/if}
  {/if}
</div>

<script lang="ts">
  import Analytics from './Analytics.svelte'
  import { paired } from './paired'
  import { onMount } from 'svelte'
  import { request } from './session'
  import { openResearch } from './operations.js'
  import { fmt, status, usage, utc } from './metrics'
  import type { Campaign } from './types'
  import {
    stages,
    phase,
    unique,
    caution,
    links,
    type Snapshot,
    type Ref,
    type Track,
  } from './portfolio'
  let {
    c,
    campaigns,
    select,
    stale,
    hidden,
    graph,
    chat,
  }: {
    c: Campaign
    campaigns: Campaign[]
    select: (s: string) => void
    stale: boolean
    hidden: boolean
    graph: () => void
    chat: () => void
  } = $props()
  const tabs = [
    'Overview',
    'Progress',
    'Compare',
    'Analytics',
    'Lineage',
    'Reviews',
    'Agents',
    'Reports',
  ]
  let tab = $state('Overview'),
    search = $state(''),
    person = $state(''),
    goal = $state(''),
    stage = $state(-1),
    limit = $state(20)
  let snap = $state.raw<Snapshot>(),
    updated = $state(''),
    failed = $state(false),
    busy = $state(false)
  let picks = $state<number[]>([]),
    focus = $state<number>(),
    mode = $state('Tree'),
    trail = $state<number[]>([])
  let data = $state.raw<Snapshot>(),
    error = $state(false)
  let previous = $state<number>(),
    storageKey = $derived('arc.review.' + c.name)
  let stop: AbortController | undefined
  type Claim = { id: number; subject: string; group: string; status: string; review?: boolean }
  let claims = $state.raw<Claim[]>()
  let warnings = $derived(claims?.filter((k) => k.review || k.group === 'warnings') ?? [])
  function seeClaim(id: number) {
    openResearch(c, { claim: id })
  }
  function metrics(r?: Ref) {
    if (!r?.body || r.kind !== 'evaluation' || r.metadata?.stale) return []
    try {
      return paired(JSON.parse(r.body))
    } catch {
      return []
    }
  }
  let depth = 1
  async function load(more = false) {
    if (busy || stale) return
    busy = true
    stop = new AbortController()
    const timer = setTimeout(() => stop?.abort(), 20000)
    try {
      const read = async (offset = 0): Promise<Snapshot> => {
        const res = await request(
          '/research?' +
            new URLSearchParams({
              campaign: c.name,
              activity: '1',
              frontier_offset: String(offset),
            }),
          { signal: stop!.signal },
        )
        if (!res.ok) throw Error()
        const d = await res.json()
        if (!Array.isArray(d.frontier) || !Array.isArray(d.nodes) || !Array.isArray(d.edges))
          throw Error()
        return d
      }
      const first = await read()
      if (!c.config.objective && !first.nodes.length) claims = []
      else
        try {
          const res = await request(
            '/research?' +
              new URLSearchParams({
                campaign: c.name,
                tool: 'knowledge.search',
                origin: 'research',
              }),
            { signal: stop.signal },
          )
          const list = res.ok ? (await res.json()).items : null
          claims = Array.isArray(list) ? list : undefined
        } catch {
          claims = undefined
        }
      for (let i = 1; i < depth + Number(more) && first.frontier_next != null; i++) {
        const page = await read(first.frontier_next)
        first.frontier = unique([...first.frontier, ...page.frontier])
        first.frontier_next = page.frontier_next
      }
      if (more) depth++
      snap = first
      failed = false
      updated = utc(new Date().toISOString())
    } catch {
      failed = true
    } finally {
      busy = false
      clearTimeout(timer)
    }
  }
  onMount(() => {
    previous = Number(localStorage.getItem(storageKey)) || undefined
    void load()
    const timer = setInterval(() => {
      if (!document.hidden && !hidden) void load()
    }, 45000)
    return () => {
      clearInterval(timer)
      stop?.abort()
    }
  })
  let records = $derived(
    unique([
      ...(c.briefing?.recent ?? []),
      ...(c.briefing?.results ?? []),
      ...(snap?.nodes ?? []),
    ]).sort((a, b) => b.id - a.id),
  )
  let evaluation = $derived(records.find((r) => r.kind === 'evaluation'))
  let latest = $derived(records[0]?.id)
  let pending = $derived(snap?.awaiting_assessment ?? [])
  let ids = $derived(new Set(pending.map((r) => r.id)))
  let tracks = $derived(snap?.frontier ?? [])
  let agents = $derived(c.agents ?? [])
  const owners = (t: Track) => agents.filter((a) => a.investigation === t.id).map((a) => a.agent)
  const topic = (t: Track) => t.goal_title || 'No linked goal'
  let filtered = $derived(
    tracks.filter(
      (t) =>
        (!person || t.author === person || owners(t).includes(person)) &&
        (!goal || topic(t) === goal) &&
        [t.title, t.body, t.outcome?.title, t.assignment, t.author, t.id, topic(t)]
          .join(' ')
          .toLowerCase()
          .includes(search.trim().toLowerCase()),
    ),
  )
  let goals = $derived(
    (c.agenda?.goals ?? []).map((g) => {
      const work = tracks.filter((t) => t.goal === g.id)
      return {
        ...g,
        total: work.length,
        done: work.filter((t) => t.status === 'completed').length,
        blocked: work.filter((t) => phase(t, ids) === 5).length,
      }
    }),
  )
  let buckets = $derived(stages.map((_, i) => filtered.filter((t) => phase(t, ids) === i)))
  let rows = $derived(stage < 0 ? filtered : buckets[stage])
  let chosen = $derived(
    picks.map((id) => tracks.find((t) => t.id === id)).filter((t): t is Track => !!t),
  )
  let activity = $derived(
    records
      .filter((r) => !person || r.author === person)
      .filter((r) =>
        [r.title, r.body, r.kind, r.status].join(' ').toLowerCase().includes(search.toLowerCase()),
      ),
  )
  let review = $derived(c.agenda?.waiting)
  let note = $derived(c.briefing?.analist?.details?.concern)
  let next = $derived(c.briefing?.mastermind?.details?.next_step)
  let summary = $derived(c.briefing?.mastermind)
  let newer = $derived(
    summary &&
      records.find(
        (r) =>
          r.id > summary!.id &&
          ['evaluation', 'finding', 'conclusion', 'decision', 'report'].includes(r.kind ?? ''),
      ),
  )
  let budget = $derived(usage(c))
  const inspect = (id: number) => openResearch(c, { record: id })
  const manage = () => openResearch(c, { tab: 'investigations' })
  function reset() {
    stage = -1
    goal = person = search = ''
    limit = 20
  }
  function navigate(t: string) {
    tab = t
    limit = 20
    focus = undefined
    trail = []
  }
  function choose(i: number) {
    stage = stage === i ? -1 : i
    limit = 20
  }
  function branch(id: number) {
    if (focus != null) trail = [...trail, focus]
    focus = id
  }
  let lastFocus: number | undefined
  let track = $derived(tracks.find((t) => t.id === focus))
  let item = $derived(
    data?.nodes.find((n) => n.id === focus) ?? track ?? records.find((n) => n.id === focus),
  )
  let edges = $derived(data && focus != null ? links(data.edges, focus) : [])
  $effect(() => {
    const id = focus
    const campaign = c.name
    const stamp = updated
    if (id == null) return
    const controller = new AbortController()
    if (lastFocus !== id) data = undefined
    lastFocus = id
    error = false
    request('/research?' + new URLSearchParams({ campaign, node: String(id), activity: '1' }), {
      signal: controller.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error()
        const d = await r.json()
        if (!d.nodes?.some((n: Ref) => n.id === id) || !Array.isArray(d.edges)) throw Error()
        if (!controller.signal.aborted) data = d
      })
      .catch(() => {
        if (!controller.signal.aborted) error = true
      })
    return () => controller.abort()
  })
</script>

{#snippet record(r: Ref)}
  <button class="entry" onclick={() => branch(r.id)}>
    <small>
      #{r.id} · {r.kind ?? 'Record'} · {r.status ?? 'Status unavailable'}
      {r.created ? ' · ' + utc(r.created).slice(0, 16) + ' UTC' : ''}
    </small>
    {#if caution(snap?.edges ?? [], r)}<strong class="warn">
        {caution(snap?.edges ?? [], r)} ·
      </strong>{/if}{r.title} ↗
  </button>
{/snippet}
{#snippet measurements(r?: Ref)}
  {const values = $derived(metrics(r))}
  {#if r && values.length}
    <div class="measures">
      <small>Paired measurements · #{r.id} · Candidate minus baseline</small>
      {#each values.slice(0, 3) as v}
        <button
          class="entry"
          title={'Run ' + v[0] + ' · Seed ' + v[1]}
          onclick={() => inspect(r.id)}
        >
          <b>{v[2]}</b>
          {v[3]} → {v[4]} ({v[5] > 0 ? '+' : ''}{Number(v[5].toPrecision(5))})
          <small>Run {v[0]} · Seed {v[1]}</small>
        </button>
      {/each}
      {#if values.length > 3}<button onclick={() => inspect(r.id)}>All measurements ↗</button>{/if}
    </div>
  {/if}
{/snippet}
{#snippet info(t: Track)}
  <small>#{t.id} · {t.status} · {topic(t)}</small>
  <h3>{t.title}</h3>
  <p>{t.body || 'Method not recorded'}</p>
  <h4>Success criterion</h4>
  {c.agenda?.goals.find((g) => g.id === t.goal)?.criterion || 'Unspecified'}
  <h4>Assignment</h4>
  {owners(t).join(', ') || t.assignment || 'No active agent linked'} · Proposed by {t.author ||
    'unknown'}
  {#if t.reason}<h4>Priority rationale</h4>
    {t.reason}{/if}
  {#each t.blocked_by ?? [] as b}<button onclick={() => branch(b)}>Waiting on #{b}</button>{/each}
  <h4>Recorded outcome</h4>
  {#if t.outcome}{@render record(t.outcome)}{@render measurements(
      records.find((r) => r.id === t.outcome?.id),
    )}{:else}No linked result{/if}
  <button onclick={() => inspect(t.id)}>Inspect evidence ↗</button>
{/snippet}
<section
  class="director"
  hidden={hidden ? true : undefined}
  inert={stale}
  aria-label="Research command centre"
>
  <div class="bar">
    <select
      aria-label="Research campaign"
      value={c.name}
      onchange={(e) => select(e.currentTarget.value)}
    >
      {#each campaigns as a}<option value={a.name}>{a.name} · {status(a)}</option>{/each}
    </select>
    <nav aria-label="Research views">
      {#each tabs as t}<button aria-pressed={tab === t} onclick={() => navigate(t)}>
          {t}{t === 'Compare' && picks.length ? ' · ' + picks.length : ''}
        </button>{/each}
    </nav>
    <button onclick={() => document.querySelector('#operations')?.scrollIntoView()}>
      Controls ↓
    </button>
  </div>
  <div class="sheet">
    <div class="line">
      <small>{c.repository} / {status(c)}</small>
      <button disabled={busy} onclick={() => load()}>
        {busy ? 'Refreshing…' : failed ? 'Retry' : updated.slice(11) + ' UTC ↻'}
      </button>
    </div>
    {#if failed}<p class="warn" role="alert">
        Research unavailable. {updated
          ? 'Last retrieved ' + updated + ' UTC. Displayed records may be stale.'
          : 'No research snapshot.'}
      </p>{/if}
    <h2>{c.config.objective || 'Mission pending review'}</h2>
    <Analytics visible={tab === 'Analytics'} {records} {inspect} />
    {#if c.blockers.length || review || note || pending.length || warnings.length}
      <button class="alert" onclick={() => navigate('Reviews')}>
        Review needed · {c.blockers[0] ||
          review?.question ||
          warnings[0]?.subject ||
          note ||
          pending[0]?.title} →
      </button>
    {/if}
    {#if tab === 'Overview'}
      <div class="split">
        <div>
          <div class="line">
            <h3>Investigations</h3>
            <small>{filtered.length} matched / {tracks.length} loaded</small>
          </div>
          <div class="rail">
            {#each buckets as b, i}{#if b.length}<button
                  data-i={i}
                  title={stages[i] + ' · ' + b.length}
                  style:flex={b.length}
                  aria-pressed={stage === i}
                  onclick={() => choose(i)}
                ></button>{/if}{/each}
          </div>
          <div class="keys">
            {#each buckets as b, i}<button
                data-i={i}
                aria-pressed={stage === i}
                onclick={() => choose(i)}
              >
                <i></i>{stages[i]} <b>{b.length}</b>
              </button>{/each}
          </div>
          <small>
            Completed work includes negative results. Review counts use linked outcomes in the
            visible queue.
          </small>
        </div>
        <div>
          <div class="line">
            <h3>Latest briefing</h3>
            <button onclick={() => navigate('Reports')}>
              {previous
                ? records.filter((r) => r.id > previous!).length + ' new in feed'
                : 'Recent work'} →
            </button>
          </div>
          {#if newer}<small>Newer than the briefing</small>{@render record(
              newer,
            )}{:else if summary}{@render record(summary)}{:else if records.length}{@render record(
              records[0],
            )}{:else}<p>No briefing recorded.</p>{/if}
          {#if next && !newer}<p class="short">Next · {next}</p>{/if}
        </div>
      </div>
    {/if}
    {#if tab === 'Overview'}
      {#if evaluation && !caution(snap?.edges ?? [], evaluation)}{@render measurements(
          evaluation,
        )}{/if}
      <div class="line overview-links">
        <button onclick={() => navigate('Agents')}>
          {agents.length} agents · {fmt(c.spent)} / {fmt(budget.limit)}
          {c.synthetic || c.mode === 'fixture' ? 'units' : 'tokens'} →
        </button>
        <button onclick={() => navigate('Reviews')}>
          {pending.length} awaiting assessment in queue →
        </button>
        <button onclick={() => openResearch(c)}>Findings &amp; evidence ↗</button>
      </div>
      {#if c.discovery?.leads}<small>
          {fmt(c.discovery.leads)} indexed leads · Review source material before relying on a lead.
        </small>{/if}
    {/if}
    {#if tab === 'Overview' || tab === 'Reviews'}
      {#if claims?.length}
        <h3>Research claims · first page</h3>
        {#each [...warnings, ...claims.filter((k) => !warnings.includes(k) && k.group !== 'history')].slice(0, tab === 'Overview' ? 3 : claims.length) as k}
          <button class="entry" onclick={() => seeClaim(k.id)}>
            <b class={{ warn: warnings.includes(k) }}>
              K{k.id} · {k.status}{k.review ? ' · Review requested' : ''}
            </b>
            {k.subject} ↗
          </button>
        {/each}
      {:else if !claims && !busy}<small>
          Claim status unavailable. Verify conclusions in Findings & evidence.
        </small>{/if}
    {/if}
    {#if (tab === 'Progress' || tab === 'Overview') && goals.length}
      <div class="line">
        <h3>Goals · {goals.length}</h3>
        <small>
          Completed / loaded investigations · {snap?.frontier_next != null
            ? 'partial list'
            : 'workflow progress'}
        </small>
      </div>
      {#each goals.slice(0, tab === 'Overview' ? 4 : goals.length) as g}
        <div class="goal">
          <button
            class="entry"
            aria-pressed={goal === g.title}
            disabled={!g.total}
            onclick={() => {
              goal = goal === g.title ? '' : g.title
              stage = -1
            }}
          >
            <b>{g.title}</b><small>
              {g.status}{g.blocked ? ' · ' + g.blocked + ' blocked' : ''}
            </small>
          </button>
          {#if g.total}<progress
              value={g.done}
              max={g.total}
              title="Completed investigations, including negative results"
            ></progress><b>{g.done}/{g.total}</b>{:else}<small>No linked work</small>{/if}
        </div>
        {#if tab === 'Progress'}<details>
            <summary>Criterion and sources · {g.evidence.length}</summary>
            {g.criterion || 'No criterion recorded'}
            {#each g.evidence as id}<button onclick={() => branch(id)}>
                Evidence #{id}
              </button>{/each}
          </details>{/if}
      {/each}
      {#if tab === 'Overview' && goals.length > 4}<button onclick={() => navigate('Progress')}>
          All goals →
        </button>{/if}
    {/if}
    {#if ['Overview', 'Progress', 'Compare', 'Lineage'].includes(tab)}
      <div class="line">
        <h3>{tab === 'Lineage' ? 'Research lineage' : 'Research portfolio'} · {rows.length}</h3>
        <div>
          <button onclick={manage}>Direct work ↗</button>
          <button onclick={() => navigate('Compare')} disabled={!picks.length}>
            Compare selected ({picks.length})
          </button>
        </div>
      </div>
      {#if tab === 'Lineage'}
        <div class="keys">
          {#each ['Tree', 'Chronology'] as m}<button
              aria-pressed={mode === m}
              onclick={() => {
                mode = m
                reset()
              }}
            >
              {m}
            </button>{/each}<button onclick={graph}>Exploration graph ↗</button>
        </div>
      {/if}
      <div class="filters">
        <input
          type="search"
          placeholder="Search research"
          aria-label="Search research"
          bind:value={search}
        />
        {#if tab !== 'Lineage' || mode === 'Tree'}
          <select aria-label="Stage" bind:value={stage}>
            <option value={-1}>All stages</option>{#each stages as s, i}<option value={i}>
                {s}
              </option>{/each}
          </select>
          <select aria-label="Goal" bind:value={goal}>
            <option value="">All goals</option>{#each [...new Set(tracks.map(topic))] as g}<option>
                {g}
              </option>{/each}
          </select>
        {/if}
        <select aria-label="Researcher" bind:value={person}>
          <option value="">
            All researchers
          </option>{#each [...new Set([...tracks.map((t) => t.author), ...agents.map((a) => a.agent), ...records.map((r) => r.author)].filter(Boolean))] as author}<option>
              {author}
            </option>{/each}
        </select>
        <button onclick={reset}>Reset</button>
      </div>
      {#if tab === 'Compare'}
        <p class="warn">
          Compare methods first. Check dates, sample sizes, costs and assumptions in the evidence
          before comparing outcomes. ARC has no shared performance scale.
        </p>
        {#if picks.length}<button onclick={() => (picks = [])}>Clear comparison</button>{:else}<p>
            Select two investigations below.
          </p>{/if}
        <div class="pairs">
          {#each chosen as t}<article>{@render info(t)}</article>{/each}
        </div>
      {/if}
      {#if tab === 'Lineage'}
        {#if mode === 'Chronology'}
          <p>Recent records · newest first</p>
          {#each activity.slice(0, limit) as r}{@render record(r)}{:else}No matching activity{/each}
          {#if activity.length > limit}<button onclick={() => (limit += 20)}>
              Show more records
            </button>{/if}
          <button onclick={() => openResearch(c, { tab: 'activity' })}>
            Search full history ↗
          </button>
        {:else}
          {#each [...new Set(rows.map(topic))] as g (g)}
            <details>
              <summary>{g} · {rows.filter((t) => topic(t) === g).length}</summary>
              {#each rows.filter((t) => topic(t) === g) as t}
                <details>
                  <summary>{stages[phase(t, ids)]} / {t.title}</summary>
                  <button onclick={() => branch(t.id)}>Trace relationships →</button>
                  {#if t.outcome}{@render record(t.outcome)}{/if}
                  {#each t.blocked_by ?? [] as id}<button onclick={() => branch(id)}>
                      Depends on #{id}
                    </button>{/each}
                </details>
              {/each}
            </details>
          {:else}No matching investigations. Open the exploration graph for other record types.{/each}
        {/if}
      {:else}
        {#each rows.slice(0, tab === 'Overview' ? 6 : limit) as t (t.id)}
          {const i = $derived(phase(t, ids))}
          <div class="row" data-i={i}>
            <input
              type="checkbox"
              aria-label={'Compare ' + t.title}
              checked={picks.includes(t.id)}
              disabled={picks.length >= 2 && !picks.includes(t.id)}
              onchange={() =>
                (picks = picks.includes(t.id) ? picks.filter((x) => x !== t.id) : [...picks, t.id])}
            />
            <button onclick={() => branch(t.id)}>
              {t.title}<small>
                {topic(t)} · {owners(t).join(', ') || t.author || 'Unassigned'}
              </small>
            </button>
            <div
              class="lane"
              title="Current workflow position. Completion does not imply validation."
            >
              {#each stages as _, j}<i class={{ on: i === j }}></i>{/each}
            </div>
            <span>{i === 6 ? t.status : stages[i]}</span>
            {#if t.outcome}<button onclick={() => branch(t.outcome!.id)}>
                {caution(snap?.edges ?? [], t.outcome) || t.outcome.title} ↗
              </button>{:else}<small>
                {t.blocked_by?.length
                  ? 'Waiting for #' + t.blocked_by.join(', #')
                  : 'No outcome yet'}
              </small>{/if}
          </div>
        {:else}{#if snap}<p>
              {tracks.length
                ? 'No matches. Adjust your filters.'
                : 'No ARC investigations recorded. Repository documents are separate from this queue.'}
            </p>{/if}
        {/each}
        {#if tab === 'Overview' && rows.length > 6}<button onclick={() => navigate('Progress')}>
            View all {rows.length} →
          </button>{:else if tab !== 'Overview' && rows.length > limit}<button
            onclick={() => (limit += 20)}
          >
            Show more
          </button>{/if}
      {/if}
      {#if snap?.frontier_next != null}<button disabled={busy} onclick={() => load(true)}>
          Partial portfolio · Load more investigations
        </button>{/if}
    {:else if tab === 'Reviews'}
      <h3>Decisions & blockers</h3>
      {#if review}<p>{review.question} · {review.reason} {review.options}</p>{/if}
      {#each c.blockers as b}<p class="warn">{b}</p>{/each}
      {#if note}<p class="warn">{note}</p>{/if}
      {#if c.mode === 'subscription'}<button onclick={chat}>
          Discuss direction in chat ↗
        </button>{/if}
      <button onclick={() => openResearch(c)}>Review claims & evidence ↗</button>
      <h3>Awaiting independent assessment</h3>
      {#each pending as r}{@render record(r)}{:else}{snap
          ? 'No pending records returned.'
          : 'Queue unavailable.'}{/each}
      <h3>Recent assessments</h3>
      {#each [c.briefing?.analist, summary] as r}{#if r}{@render record(r)}
          <p>{r.body} {r.details?.next_step}</p>{/if}{/each}
      <h3>Decision history</h3>
      {#each c.agenda?.history ?? [] as d}<details>
          <summary>{d.title} · {d.status}</summary>{d.reason}
          {d.decision}
          {#each d.evidence ?? [] as id}<button onclick={() => inspect(id)}>
              Evidence #{id}
            </button>{/each}
        </details>{/each}
      {#each records.filter( (r) => ['decision', 'conclusion', 'assessment'].includes(r.kind ?? '') ) as r}{@render record(
          r,
        )}{/each}
      <button onclick={() => openResearch(c, { tab: 'activity' })}>Full history ↗</button>
    {:else if tab === 'Agents'}
      <div class="line">
        <h3>Agent assignments · {agents.length}</h3>
        <button onclick={manage}>Assign priorities ↗</button>
      </div>
      <p>
        {budget.warning} · {fmt(c.spent)} / {fmt(budget.limit)}
        {c.synthetic || c.mode === 'fixture' ? 'units' : 'tokens'}
      </p>
      {#if budget.ratio != null}<progress aria-label="Budget consumed" value={budget.ratio} max="1"
        ></progress>{/if}
      {#each agents as a}
        {const t = $derived(tracks.find((t) => t.id === a.investigation))}
        <article>
          <b>{a.agent} / {a.role} · {a.cancelling ? 'Cancelling' : a.state}</b>
          <p>
            {a.task || t?.title || 'Task unavailable'} · {fmt(a.elapsed_seconds)} s · {fmt(
              a.reserved_tokens,
            )} tokens reserved
          </p>
          {#if a.investigation}<button onclick={() => branch(a.investigation!)}>
              {t ? topic(t) : 'Investigation #' + a.investigation} →
            </button>{/if}
        </article>
      {:else}<p>No active assignments reported.</p>{/each}
      {#if c.capacity_status?.waiting}<p class="warn">{c.capacity_status.waiting}</p>{/if}
      {#each [5, 0, 4] as i}<button
          onclick={() => {
            reset()
            stage = i
            navigate('Progress')
          }}
        >
          {stages[i]} · {tracks.filter((t) => phase(t, ids) === i).length} →
        </button>{/each}
      {#if snap?.week?.length}
        <h3>Evaluations by day · UTC</h3>
        {#each snap.week as d}<div
            class="day"
            title={fmt(d.tokens) + ' tokens · ' + d.accepted + ' accepted'}
          >
            {d.day}<progress
              max={Math.max(1, ...snap.week.map((w) => w.evaluations))}
              value={d.evaluations}
            ></progress>{d.evaluations}
          </div>{/each}
      {/if}
    {:else if tab === 'Reports'}
      <div class="line">
        <h3>Recent activity</h3>
        <button
          disabled={!latest || failed}
          onclick={() => {
            if (latest) {
              previous = latest
              localStorage.setItem(storageKey, String(latest))
            }
          }}
        >
          Mark feed reviewed
        </button>
      </div>
      <p>
        {previous
          ? 'New marks records after #' + previous + ' on this browser.'
          : 'No review marker on this browser.'} Only recent records are shown.
      </p>
      {#each records.slice(0, limit) as r}{#if previous && r.id > previous}<b>
            New
          </b>{/if}{@render record(r)}{/each}
      {#if records.length > limit}<button onclick={() => (limit += 20)}>Show older</button>{/if}
      <button onclick={() => openResearch(c, { tab: 'activity' })}>Browse full activity ↗</button>
    {/if}
  </div>
  {#if focus != null}
    {#key focus}<aside aria-label="Branch detail">
        <div class="line">
          <button
            onclick={() => {
              focus = trail.at(-1)
              trail = trail.slice(0, -1)
            }}
          >
            ← {trail.length ? 'Back' : 'Portfolio'}
          </button><button
            onclick={() => {
              focus = undefined
              trail = []
            }}
          >
            Close ×
          </button>
        </div>
        {#if error}<p class="warn">
            Relationships unavailable. Check the original evidence.
          </p>{:else if !data}Loading relationships…{/if}
        {#if item}
          {#if caution(data?.edges ?? [], item)}<p class="warn">
              {caution(data?.edges ?? [], item)}
            </p>{/if}
          {#if track}{@render info(track)}{:else}
            <small>{item.kind} · {item.status} · {item.author} · {utc(item.created)} UTC</small>
            <h3>{item.title}</h3>
            {#if metrics(item).length}{@render measurements(item)}{:else}<p>{item.body}</p>{/if}
            {#if item.details?.concern}<p class="warn">{item.details.concern}</p>{/if}
            {#if item.details?.next_step}<p>Next · {item.details.next_step}</p>{/if}
            <button onclick={() => inspect(item.id)}>Inspect evidence ↗</button>
          {/if}{/if}
        <h3>Linked records · {edges.length}</h3>
        {#if data?.next}<p>Partial neighbourhood</p>{/if}
        {#each edges as e}
          <button class="entry" onclick={() => branch(e.other)}>
            <small>
              #{e.source} → {e.relation.replaceAll('_', ' ')} → #{e.target}
            </small>{data?.nodes.find((r) => r.id === e.other)?.title || '#' + e.other}
          </button>
        {:else}{#if data}No direct links returned.{/if}{/each}
      </aside>{/key}
  {/if}
</section>

<style>
  :global(.dashboard:has(.director:not([hidden]))) {
    height: auto;
    min-height: 100dvh;
    background: #f3f6fb;
  }
  :global(.dashboard:has(.director:not([hidden])) .workspace) {
    flex: none;
    height: 85dvh;
    background: var(--bg);
  }
  :global(.dashboard:has(.director:not([hidden])) .mast) {
    background: white;
    color: #142345;
    border-color: #dbe3ef;
  }
  :global(.dashboard:has(.director:not([hidden])) .mast h1) {
    order: -1;
    margin-right: auto;
    gap: 9px;
  }
  :global(.dashboard:has(.director:not([hidden])) .mast h1 span) {
    color: #607089;
  }
  :global(.dashboard:has(.director:not([hidden])) .mast button),
  .director button,
  .director select,
  .director input:not([type='checkbox']) {
    font:
      500 13px/1.45 Inter,
      sans-serif;
    letter-spacing: normal;
    text-transform: none;
    background: white;
    border: 1px solid #d6dfed;
    border-radius: 6px;
    color: #204a99;
    padding: 7px 11px;
    max-width: 100%;
  }
  :global(.dashboard:has(.director:not([hidden])) .mast #add),
  :global(.dashboard:has(.director:not([hidden])) .mast h1 b) {
    background: #2355db;
    color: white;
    border-radius: 6px;
  }
  :global(.dashboard:has(.director:not([hidden])) .show-log) {
    background: white;
    color: #244289;
    border-color: #ccd6e5;
  }
  .director {
    font:
      400 14px/1.5 Inter,
      sans-serif;
    color: #172b49;
    font-variant-numeric: tabular-nums;
    overflow-wrap: break-word;
    color-scheme: light;
    --rule: #dee5ef;
    --blue: #2258d9;
    --tone: #8797ad;
  }
  .director :focus-visible {
    outline: 2px solid #2258d9;
    outline-offset: 1px;
  }
  .bar,
  .line,
  .keys,
  .filters,
  nav,
  .day {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .bar,
  .line {
    justify-content: space-between;
  }
  .bar {
    padding: 0 3%;
    background: white;
    border-bottom: 1px solid var(--rule);
  }
  .bar button,
  .line button,
  .keys button,
  .director .line button {
    white-space: nowrap;
  }
  .bar select {
    max-width: min(240px, 65%);
  }
  .director button {
    height: auto;
  }
  .director .alert {
    height: auto;
    white-space: normal;
    overflow-wrap: break-word;
  }
  .director .keys button {
    border: none;
    color: #273c58;
  }
  .director .entry,
  .director .row button {
    border: 0;
    color: #193151;
  }
  .director nav button {
    border: 0;
    border-bottom: 3px solid transparent;
    background: white;
    border-radius: 0;
    padding: 13px 4px;
  }
  .director nav button[aria-pressed='true'] {
    color: #1a51cf;
    border-color: #1a51cf;
  }
  .director .alert {
    width: 100%;
    display: block;
  }
  .director .overview-links {
    margin-bottom: 12px;
  }
  .director input[type='checkbox'] {
    width: 16px;
    height: 16px;
    padding: 0;
    background: white;
  }
  .director .bar nav {
    flex-wrap: nowrap;
    overflow-x: auto;
  }
  .director .bar nav button {
    flex: none;
  }
  .director .line > div {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .director .sheet {
    min-height: calc(100dvh - 100px);
  }
  nav {
    gap: 14px;
  }
  nav button,
  .entry,
  .row button,
  .keys button {
    border: 0;
    text-align: left;
    color: inherit;
  }
  nav button {
    padding: 15px 3px;
    border-radius: 0;
    border-bottom: 3px solid transparent;
  }
  button:hover,
  button[aria-pressed='true'] {
    background: #edf4ff;
    color: var(--blue);
  }
  nav button[aria-pressed='true'] {
    background: white;
    border-color: var(--blue);
    font-weight: 600;
  }
  .sheet {
    overflow-wrap: anywhere;
    max-width: 1380px;
    margin: 0 auto;
    padding: 18px 4% 32px;
    min-height: 65vh;
  }
  h2 {
    font-size: clamp(18px, 1.6vw, 24px);
    letter-spacing: -0.035em;
    line-height: 1.35;
    max-width: 960px;
    margin: 6px 0 14px;
  }
  small {
    display: block;
    color: #586d86;
    font-size: 12px;
    font-weight: 400;
  }
  h3 {
    margin: 14px 0;
    font-size: 16px;
    letter-spacing: -0.02em;
  }
  h4 {
    margin: 12px 0 3px;
    color: #556582;
  }
  p {
    margin: 8px 0;
    white-space: pre-wrap;
  }
  button.alert,
  .warn {
    color: #894505;
    background: #fff5dc;
    border-color: #f7d89c;
    text-align: left;
    padding: 8px 12px;
  }
  .split {
    display: grid;
    grid-template-columns: 1fr 1fr;
    background: white;
    border: 1px solid var(--rule);
    border-radius: 10px;
    margin: 16px 0;
    overflow: hidden;
  }
  .split > div {
    padding: 4px 20px 16px;
    min-width: 0;
  }
  .split > div + div {
    border-left: 1px solid var(--rule);
  }
  .short,
  .split .entry,
  .row button {
    display: -webkit-box;
    -webkit-line-clamp: 3;
    line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .rail {
    display: flex;
    height: 18px;
    border-radius: 4px;
    gap: 2px;
    background: #eff3fa;
    margin: 4px 0 10px;
  }
  .rail button {
    background: var(--tone);
    border: 0;
    padding: 0;
    min-width: 6px;
    border-radius: 3px;
  }
  .rail button[aria-pressed='true'] {
    outline: 2px solid #12274b;
    outline-offset: 1px;
  }
  [data-i='1'] {
    --tone: #245be1;
  }
  [data-i='2'] {
    --tone: #8467cf;
  }
  [data-i='3'] {
    --tone: #db8e17;
  }
  [data-i='4'] {
    --tone: #148676;
  }
  [data-i='5'] {
    --tone: #d6514a;
  }
  [data-i='6'] {
    --tone: #bcc7d4;
  }
  .keys {
    gap: 3px;
    margin-bottom: 7px;
  }
  .keys button {
    padding: 5px 7px;
  }
  .keys i {
    display: inline-block;
    background: var(--tone);
    height: 9px;
    width: 9px;
    border-radius: 2px;
    margin-right: 6px;
  }
  .filters {
    margin: 4px 0 12px;
  }
  .filters select {
    max-width: 220px;
    color: #233b59;
  }
  .filters input {
    flex: 1;
    min-width: 170px;
  }
  .row {
    display: grid;
    grid-template-columns: 20px 2fr 1fr 100px 1.5fr;
    gap: 12px;
    align-items: center;
  }
  .row,
  article,
  details,
  .entry {
    border: 0;
    border-bottom: 1px solid var(--rule);
    background: white;
    padding: 10px 14px;
    border-radius: 0;
  }
  .entry {
    width: 100%;
    display: block;
  }
  .row button {
    padding: 2px;
  }
  .row span {
    font-size: 13px;
  }
  .lane {
    display: flex;
    gap: 3px;
  }
  .lane i {
    background: #ecf0f6;
    flex: 1;
    height: 10px;
    border-radius: 2px;
  }
  .lane .on {
    background: var(--tone);
  }
  .goal {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(65px, 1fr) auto;
    align-items: center;
    gap: 12px;
    background: white;
    border-bottom: 1px solid var(--rule);
    padding-right: 12px;
  }
  .goal progress {
    width: 100%;
  }
  .goal button[aria-pressed='true'] {
    background: #e6efff;
  }
  .director .entry:hover,
  .director .row button:hover,
  .director .keys button[aria-pressed='true'] {
    background: #edf4ff;
    color: var(--blue);
  }
  .pairs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  article {
    min-width: 0;
  }
  details details {
    border-left: 2px solid #b3cafb;
    margin: 7px;
  }
  summary {
    color: #1849ad;
    padding: 4px;
  }
  progress,
  input {
    accent-color: var(--blue);
  }
  .day {
    margin: 6px 0;
  }
  aside {
    position: fixed;
    inset: 0 0 0 auto;
    width: min(490px, 100%);
    background: white;
    box-shadow: 0 0 32px #152d5833;
    overflow: auto;
    padding: 0 22px 40px;
    z-index: 20;
  }
  aside .line {
    position: sticky;
    top: 0;
    background: white;
    padding: 16px 0;
  }
  @media (max-width: 1080px) {
    :global(.dashboard:has(.director:not([hidden])) .workspace) {
      height: auto;
    }
    .bar {
      padding-top: 8px;
    }
    nav {
      order: 3;
      width: 100%;
      overflow: auto;
      flex-wrap: nowrap;
    }
    nav button {
      flex: none;
    }
  }
  @media (max-width: 760px) {
    .split {
      grid-template-columns: 1fr;
    }
    .split > div + div {
      border: 0;
      border-top: 1px solid var(--rule);
    }
    .sheet {
      overflow-wrap: anywhere;
      padding: 12px;
    }
    .row {
      grid-template-columns: 20px 1fr 82px;
      gap: 5px;
      padding: 9px;
    }
    .row > :last-child {
      grid-column: 2/-1;
    }
    .lane {
      display: none;
    }
    .filters select {
      max-width: 48%;
    }
    .bar select {
      max-width: 65%;
    }
    .pairs article {
      padding: 6px;
      font-size: 12px;
    }
  }
</style>

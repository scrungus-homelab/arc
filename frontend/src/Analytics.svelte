<script lang="ts">
  import { rankings, csv, parseRows, read, parseGates, type Gate, type Row } from './archive'
  import type { Ref } from './portfolio'
  import { paired } from './paired'
  let {
    visible,
    records,
    inspect,
  }: { visible: boolean; records: Ref[]; inspect: (id: number) => void } = $props()
  let rows = $state.raw<Row[]>([]),
    gates = $state.raw<Gate[]>([]),
    error = $state(''),
    sources = $state(''),
    busy = $state(false)
  let period = $state(''),
    timeframe = $state(''),
    conditions = $state(''),
    regime = $state(''),
    search = $state(''),
    selected = $state(''),
    decision = $state(''),
    gate = $state(''),
    query = $state(''),
    limit = $state(25),
    minimum = $state(30)
  const options = (rs: Row[], k: keyof Row) => [...new Set(rs.map((r) => String(r[k])))].sort()
  async function ingest(files: FileList | null) {
    if (!files?.length) return
    busy = true
    error = ''
    try {
      const next: Row[] = [],
        questions: Gate[] = []
      for (const f of Array.from(files)) {
        const text = await read(f)
        if (/\.csv(\.gz)?$/i.test(f.name)) next.push(...parseRows(csv(text), f.name))
        else {
          const json = JSON.parse(text)
          if (Array.isArray(json) && json[0]?.strategy) next.push(...parseRows(json, f.name))
          else if (Array.isArray(json?.rankings)) next.push(...rankings(json))
          else questions.push(...parseGates(json))
        }
      }
      if (new Set(questions.map((q) => q.id)).size !== questions.length)
        throw Error('Duplicate question IDs. Choose one register.')
      if (
        new Set(next.map((r) => JSON.stringify(Object.values({ ...r, net: 0, settlements: 0 }))))
          .size !== next.length
      )
        throw Error('Duplicate strategy and regime. Separate periods and testing conditions.')
      rows = next
      gates = questions
      sources = Array.from(files)
        .map((f) => f.name)
        .join(' · ')
      period = options(next, 'period').at(-1) ?? ''
      timeframe = options(next, 'timeframe')[0] ?? ''
      conditions = options(next, 'conditions')[0] ?? ''
      regime = selected = search = query = gate = decision = ''
    } catch (e) {
      error = e instanceof SyntaxError ? 'Invalid JSON' : String(e)
    } finally {
      busy = false
    }
  }
  const signed = (n: number) => (n > 0 ? '+' : '') + Number(n.toPrecision(5))
  let base = $derived(
    rows.filter(
      (r) =>
        r.timeframe === timeframe &&
        r.conditions === conditions &&
        r.strategy.toLowerCase().includes(search.toLowerCase()),
    ),
  )
  let slice = $derived(base.filter((r) => r.period === period))
  let group = $derived(slice.filter((r) => !regime || r.regime === regime))
  let names = $derived(options(group, 'strategy')),
    regimes = $derived(options(slice, 'regime'))
  let cells = $derived(new Map(group.map((r) => [JSON.stringify([r.strategy, r.regime]), r])))
  let max = $derived(group.reduce((m, r) => Math.max(m, Math.abs(r.net)), 0) || 1)
  let count = $derived(group.reduce((m, r) => Math.max(m, r.settlements), 1))
  let history = $derived(
    base
      .filter((r) => r.strategy === selected && r.regime === regime)
      .sort((a, b) => a.period.localeCompare(b.period)),
  )
  let peak = $derived(history.reduce((m, r) => Math.max(m, Math.abs(r.net)), 0) || 1)
  let matching = $derived(
    gates.filter(
      (g) =>
        (!decision || g.decision === decision) &&
        [g.id, g.question].join(' ').toLowerCase().includes(query.toLowerCase()),
    ),
  )
  let current = $derived(gates.find((g) => g.id === gate))
  let runs = $derived(
    records.flatMap((r) => {
      if (r.kind !== 'evaluation' || !r.body || r.metadata?.stale || r.status === 'superseded')
        return []
      try {
        return paired(JSON.parse(r.body))
          .slice(0, 30)
          .map((v) => ({ id: r.id, metric: v[2], change: v[5], name: v[0], seed: v[1] }))
      } catch {
        return []
      }
    }),
  )
</script>

{#if visible}
  <section aria-label="Performance analysis">
    <h3>Performance & evidence</h3>
    <p>
      Open a read-only snapshot from a mounted archive. Files stay in this tab. A new selection
      replaces the previous snapshot.
    </p>
    <input
      id="archive-input"
      hidden
      aria-label="Open evidence files"
      type="file"
      multiple
      accept=".csv,.gz,.json"
      disabled={busy}
      onchange={(e) => ingest(e.currentTarget.files)}
    />
    <button disabled={busy} onclick={() => document.getElementById('archive-input')?.click()}>
      Open evidence files
    </button>
    {#if busy}Reading…{/if}
    {#if error}<p role="alert">{error} · Previous view unchanged.</p>{/if}
    {#if sources}<p>Local snapshot · {sources} · Freshness and checksums unverified</p>{:else}<p>
        Archive disconnected. Choose a question register or strategy exports for the charts.
      </p>{/if}
    {#if rows.length}
      <div class="tools">
        <label>
          Period<select bind:value={period} onchange={() => (regime = selected = '')}>
            {#each options(rows, 'period') as v}<option>{v}</option>{/each}
          </select>
        </label>
        <label>
          Timeframe<select bind:value={timeframe} onchange={() => (regime = selected = '')}>
            {#each options(rows, 'timeframe') as v}<option>{v}</option>{/each}
          </select>
        </label>
        <label>
          Conditions<select bind:value={conditions} onchange={() => (regime = selected = '')}>
            {#each options(rows, 'conditions') as v}<option>{v}</option>{/each}
          </select>
        </label>
        <input placeholder="Find a strategy" aria-label="Find a strategy" bind:value={search} />
      </div>
      {#if timeframe === 'Unspecified' || conditions === 'Unspecified'}<p>
          Testing conditions or timeframe missing. Comparability is unconfirmed.
        </p>{/if}
      <div class="tools">
        {#each regimes as v}<button
            aria-pressed={regime === v}
            onclick={() => {
              regime = regime === v ? '' : v
              selected = ''
            }}
          >
            {v}
          </button>{/each}
        <button
          onclick={() => {
            regime = selected = search = ''
          }}
        >
          Clear filters
        </button>
      </div>
      <div class="charts">
        <div>
          <h3>Net result by regime</h3>
          <small>
            Signed net · settlements. Colour intensity uses the largest absolute result in view.
          </small>
          <div class="scroll">
            <table>
              <thead>
                <tr>
                  <th>Strategy</th>{#each regime ? [regime] : regimes as v}<th>{v}</th>{/each}
                </tr>
              </thead>
              <tbody>
                {#each names.slice(0, limit) as name}<tr>
                    <th>{name}</th>{#each regime ? [regime] : regimes as v}
                      {const r = $derived(cells.get(JSON.stringify([name, v])))}
                      <td>
                        {#if r}<button
                            class="cell"
                            aria-pressed={selected === name && regime === v}
                            style:background-color={r.net === 0
                              ? '#eef2f7'
                              : 'rgba(' +
                                (r.net > 0 ? '35,180,128,' : '246,85,76,') +
                                (0.06 + (0.35 * Math.abs(r.net)) / max) +
                                ')'}
                            onclick={() => {
                              selected = name
                              regime = v
                            }}
                          >
                            {signed(r.net)} · {r.settlements}
                          </button>{:else}—{/if}
                      </td>{/each}
                  </tr>{/each}
              </tbody>
            </table>
          </div>
          {#if names.length > limit}<button onclick={() => (limit += 25)}>
              More strategies
            </button>{/if}
        </div>
        <div>
          <h3>Net result vs settlements</h3>
          <small>Vertical range ±{max} · Horizontal range 0–{count} settlements</small>
          <div class="plot">
            {#each group.slice(0, 1500) as r}
              <button
                class="dot"
                title={r.strategy +
                  ' / ' +
                  r.regime +
                  ' · ' +
                  signed(r.net) +
                  ' on ' +
                  r.settlements}
                aria-label={r.strategy + ' ' + r.regime + ' ' + signed(r.net)}
                style:left={3 + (94 * r.settlements) / count + '%'}
                style:top={50 - (45 * r.net) / max + '%'}
                style:background={r.net > 0 ? '#087656' : r.net < 0 ? '#bd3434' : '#697990'}
                onclick={() => {
                  selected = r.strategy
                  regime = r.regime
                }}
              ></button>
            {/each}
          </div>
          <small>
            {Math.min(1500, group.length)} of {group.length} observations · Select a point for history.
          </small>
        </div>
      </div>
      {#if !group.length}<p>No observations match these filters.</p>{/if}
      {#if history.length}
        <h3>{selected} · {regime}</h3>
        <p>Snapshot order by period label. Overlapping totals must not be added.</p>
        {#each history as r, i}<div class="trend">
            <button onclick={() => (period = r.period)}>{r.period}</button><meter
              min={-peak}
              max={peak}
              value={r.net}
            ></meter><span>
              {signed(r.net)} · n={r.settlements}{i
                ? ' · Δ ' + signed(r.net - history[i - 1].net)
                : ''}
            </span>
          </div>{/each}
      {/if}
      <h3>Evidence funnel</h3>
      <p>Confidence unassessed · Per-trade variability and independent validation are required.</p>
      <label>Minimum settlements <input type="number" min="1" bind:value={minimum} /></label>
      {#each [['All observations', group.length], ['Meet sample threshold', group.filter((r) => r.settlements >= minimum).length], ['Also positive', group.filter((r) => r.settlements >= minimum && r.net > 0).length]] as pair}
        <div class="trend">
          {pair[0]}<progress max={group.length || 1} value={Number(pair[1])}></progress>{pair[1]}
        </div>{/each}
      <small>
        Counts strategy–regime rows. Sample size alone cannot establish confidence or independent
        replication.
      </small>
    {/if}
    {#if gates.length}
      <h3>Question register · {matching.length} of {gates.length}</h3>
      <div class="tools">
        <input aria-label="Search questions" placeholder="Search questions" bind:value={query} />
        {#each [...new Set(gates.map((g) => g.decision))] as d}<button
            aria-pressed={decision === d}
            onclick={() => (decision = decision === d ? '' : d)}
          >
            {d} · {gates.filter((g) => g.decision === d).length}
          </button>{/each}
      </div>
      {#if current}<h3>{current.id} · {current.decision} · {current.question}</h3>
        {#each gates.filter((q) => q.links.includes(current!.id)) as child}<button
            onclick={() => (gate = child.id)}
          >
            Follow-up → {child.id}
          </button>{/each}
        {#each current.links as id}<button onclick={() => (gate = id)}>
            Parent · {id}
          </button>{/each}
        {#each Object.entries(current.details) as [k, v]}<p>
            <b>{k}</b>
            {typeof v === 'string' ? v : JSON.stringify(v)}
          </p>{/each}{/if}
      <div class="scroll">
        {#each matching as g}<button class="question" onclick={() => (gate = g.id)}>
            {g.id} · {g.decision} · {g.question}
          </button>{/each}
      </div>
    {/if}
    <h3>Recent ARC measurements</h3>
    {#each runs.slice(0, 30) as r}<button class="question" onclick={() => inspect(r.id)}>
        #{r.id} · {r.name} · Seed {r.seed} · {r.metric} · Δ {signed(r.change)}
      </button>{:else}<p>No paired measurements in recent records.</p>{/each}
  </section>
{/if}

<style>
  section button,
  section input,
  section select {
    font: inherit;
    text-transform: none;
    letter-spacing: normal;
    color: #164999;
    background: white;
    border: 1px solid #cbd7e7;
    padding: 7px;
    border-radius: 5px;
    max-width: 100%;
  }
  section h3 {
    margin: 14px 0 8px;
  }
  section p {
    margin: 10px 0;
  }
  section small {
    color: #556984;
  }
  section button:hover {
    background: #e8efff;
  }
  section {
    overflow-wrap: anywhere;
  }
  .tools,
  .charts,
  .trend {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: end;
    margin: 12px 0;
  }
  label {
    display: grid;
    max-width: 100%;
  }
  .charts {
    display: grid;
    grid-template-columns: 1.3fr 1fr;
    align-items: start;
    gap: 22px;
  }
  .charts > div {
    min-width: 0;
  }
  .scroll {
    overflow: auto;
    max-height: 390px;
  }
  table {
    background: white;
    width: 100%;
  }
  th {
    color: #43536b;
    text-align: left;
    text-transform: none;
    padding: 6px;
  }
  .cell {
    white-space: nowrap;
    color: #122747;
  }
  button[aria-pressed='true'] {
    outline: 2px solid royalblue;
  }
  .plot {
    background: white;
    height: 220px;
    position: relative;
    margin: 10px 0;
  }
  .plot:before {
    content: '';
    position: absolute;
    top: 50%;
    width: 100%;
    border-top: 1px solid #b8c4d6;
  }
  .plot .dot {
    position: absolute;
    transform: translate(-50%, -50%);
    border-radius: 50%;
    width: 12px;
    height: 12px;
    padding: 0;
    border: 1px solid white;
  }
  .trend {
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    align-items: center;
  }
  meter,
  progress,
  .question {
    width: 100%;
  }
  .question {
    text-align: left;
    margin: 2px 0;
    white-space: normal;
  }
  @media (max-width: 760px) {
    .charts {
      grid-template-columns: 1fr;
    }
  }
</style>

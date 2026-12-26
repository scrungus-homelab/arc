<script lang="ts">
  import type { Campaign, Overview, Page } from './types'
  import { utc } from './metrics'
  let {
    data,
    pages,
    move,
    polling,
    visible,
    filter,
    onchange,
  }: {
    data: Overview
    pages: Record<Page, string[]>
    move: (page: Page, cursor?: string) => void
    polling: boolean
    visible: Campaign[]
    filter: string
    onchange: (campaign: string) => void
  } = $props()
  let audit = $state(false)
  let initial = true
  $effect(() => {
    if (initial) {
      initial = false
      audit = !data.work.length && !!data.audit.length
    }
  })
  let page = $derived<Page>(audit ? 'audit' : 'work')
  let names = $derived(new Set(visible.map((c) => c.name)))
  let rows = $derived(
    data.work.filter((w) => names.has(w.campaign) && (!names.has(filter) || w.campaign === filter)),
  )
</script>

<section class="ledger" aria-label="Operations">
  <div class="strip">
    <button aria-pressed={!audit} onclick={() => (audit = false)}>Trials ledger</button>
    <button aria-pressed={audit} onclick={() => (audit = true)}>Operator history</button>
    {#if !audit}
      <span>Showing {rows.length} operations</span>
    {/if}
    <label>
      Filter <select value={filter} onchange={(e) => onchange(e.currentTarget.value)}>
        <option value="">All campaigns</option>{#each visible as c}<option value={c.name}>
            {c.name}
          </option>{/each}
      </select>
    </label>
    {#if pages[page].length || data.older?.[page]}
      <nav aria-label="Pagination">
        <button disabled={polling || !pages[page].length} onclick={() => move(page)}>Newer</button>
        <span>Page {pages[page].length + 1}</span>
        <button
          disabled={polling || !data.older?.[page]}
          onclick={() => move(page, data.older?.[page])}
        >
          Older
        </button>
      </nav>
    {/if}
  </div>
  <div class="scroll" hidden={audit}>
    <table>
      <thead>
        <tr>
          {#each ['Campaign', 'Operation ID', 'Timestamp UTC', 'State', 'Release', 'Evidence digest', 'Artifacts'] as label}<th>
              {label}
            </th>{/each}
        </tr>
      </thead>
      <tbody id="trials">
        {#each rows as w (w.operation)}
          <tr>
            <td>{w.campaign}</td><td>{w.operation}</td><td>{utc(w.created)}</td>
            <td data-state={w.state}>
              {w.state}{#each Object.entries(w.agents ?? {}) as [role, state]}<small>
                  · {role}
                  {state}
                </small>{/each}
            </td>
            <td>{w.release || '—'}</td>
            <td>
              {#if w.evidence}<details>
                  <summary title={w.evidence}>
                    {w.evidence.slice(0, 10)}…{w.evidence.slice(-6)}
                  </summary>{w.evidence}
                </details>{:else}No receipt{/if}
            </td>
            <td>
              {#if w.evidence && /^[a-f0-9]{64}$/.test(w.evidence)}<a
                  href={'/receipts/' + w.evidence}
                >
                  Receipt ↗
                </a>{:else}—{/if}
            </td>
          </tr>
        {:else}<tr><td colspan="7">No visible trials on this page.</td></tr>{/each}
      </tbody>
    </table>
  </div>
  <div class="scroll" hidden={!audit} id="audit">
    {#each data.audit.filter((a) => !filter || a.campaign === filter) as a}
      {const title = $derived([a.campaign, a.action, utc(a.created) + ' UTC'].join(' · '))}
      {#if a.current}<details>
          <summary>{title}</summary>
          {#each Object.entries(a.current) as [field, value]}
            {const before = $derived(a.prior?.[field])}
            {#if JSON.stringify(before) !== JSON.stringify(value) && (before !== undefined || a.action === 'create')}
              <pre>{field} · {before === undefined
                  ? 'unset'
                  : JSON.stringify(before)} → {JSON.stringify(value)}</pre>
            {/if}
          {/each}
        </details>{:else}<div>{title}</div>{/if}
    {:else}No actions yet.{/each}
  </div>
</section>

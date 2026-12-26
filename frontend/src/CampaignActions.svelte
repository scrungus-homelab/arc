<script lang="ts">
  import type { Campaign } from './types'
  import { usage, fmt, finished } from './metrics'
  import { edit, openResearch, contribute } from './operations.js'
  let {
    campaign: c,
    fixtures,
    conversation,
    toggle,
  }: { campaign: Campaign; fixtures: boolean; conversation: boolean; toggle: () => void } = $props()
  let spend = $derived(usage(c))
  let reserved = $derived(c.capacity_status?.reserved ?? c.chat_reserved ?? 0)
  let available = $derived(
    c.capacity_status?.available ??
      c.admission?.remaining ??
      (spend.limit ?? 0) - c.spent - reserved,
  )
  let paused = $derived(c.desired === 'paused' && c.activity !== 'queued')
  let canStart = $derived(
    paused && !c.blockers.length && (c.mode === 'fixture' ? fixtures : c.eligible),
  )
  let more = $state<HTMLDetailsElement>()
  function propose(kind: string) {
    if (more) more.open = false
    contribute(c, kind)
  }
</script>

<div class="campaign-footer">
  <button
    class={{ meter: true, alert: spend.excess > 0 || available <= 0 }}
    aria-label="Configure token budget"
    disabled={!paused}
    onclick={() => edit('budget', c)}
    title={fmt(c.spent) + ' spent of ' + fmt(spend.limit) + (paused ? ' · Configure budget' : '')}
  >
    <span>
      {c.mode === 'fixture' || c.synthetic ? 'Test units' : 'Tokens'} · {spend.label ||
        fmt(c.spent)} used
    </span>
    {#if reserved}<span>{fmt(reserved)} reserved</span>{/if}
    <span>
      {spend.excess
        ? fmt(spend.excess) + ' over limit'
        : fmt(Math.max(available, 0)) + ' available'}
      {paused ? '↗' : ''}
    </span>
    <progress
      aria-label="Budget used"
      max="100"
      value={Math.min(100, (spend.ratio ?? (spend.excess ? 1 : 0)) * 100)}
    ></progress>
  </button>
  <nav aria-label="Campaign actions">
    <button data-research onclick={() => openResearch(c)}>Research</button>
    {#if c.mode === 'subscription'}<button data-chat aria-pressed={conversation} onclick={toggle}>
        Chat
      </button>{/if}
    {#if c.activity === 'queued' || c.desired === 'running'}
      <button onclick={() => edit('pause', c)}>
        {c.activity === 'queued' ? 'Cancel start' : 'Pause'}
      </button>
    {:else if paused}
      {#if c.recovery?.state === 'needs attention'}<button onclick={() => edit('pause', c)}>
          Pause
        </button>{/if}
      {#if !finished(c)}
        <button
          class={{ primary: canStart }}
          disabled={!canStart}
          aria-describedby={!canStart ? 'campaign-restrictions' : undefined}
          onclick={() => edit(c.approved != null ? 'resume' : 'approve', c)}
        >
          {c.approved != null ? 'Resume' : 'Start'}
        </button>
      {/if}
      <button onclick={() => edit('configure', c)}>Configure</button>
    {/if}
    {#if c.desired !== 'stopped'}
      <details
        bind:this={more}
        onfocusout={(event) => {
          if (more && event.relatedTarget instanceof Node && !more.contains(event.relatedTarget))
            more.open = false
        }}
      >
        <summary>More</summary>
        <div>
          {#if paused && finished(c)}<button
              disabled={!canStart}
              onclick={() => edit(c.approved != null ? 'resume' : 'approve', c)}
            >
              Start another run
            </button>{/if}
          <button onclick={() => propose('guidance')}>Give guidance</button>
          <button onclick={() => propose('hypothesis')}>Save hypothesis</button>
          <button onclick={() => propose('investigation')}>Queue investigation</button>
          <button class="stop" onclick={() => edit('stop', c)}>Stop permanently</button>
        </div>
      </details>
    {/if}
  </nav>
</div>

<style>
  .campaign-footer {
    margin-top: auto;
    border-top: 1px solid var(--line);
    background: #0c0e0f;
    flex-shrink: 0;
  }
  .meter {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 11px;
    width: 100%;
    background: #141719;
    border: 0;
    color: #bfc5ca;
    padding: 11px 17px;
    font:
      11px/1.4 'IBM Plex Mono',
      monospace;
    letter-spacing: 0;
    text-transform: none;
  }
  .meter span:last-of-type {
    margin-left: auto;
  }
  .meter.alert {
    color: var(--yellow);
  }
  .meter:enabled:hover,
  summary:hover {
    color: var(--accent);
    cursor: pointer;
  }
  progress {
    display: block;
    appearance: none;
    border: none;
    height: 4px;
    width: 100%;
    background: #33383b;
    accent-color: currentColor;
  }
  progress::-webkit-progress-bar {
    background: #33383b;
  }
  progress::-webkit-progress-value {
    background: currentColor;
  }
  nav {
    padding: 12px;
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
  }
  nav button,
  summary {
    white-space: nowrap;
    font:
      600 12px 'IBM Plex Mono',
      monospace;
    cursor: pointer;
    text-transform: uppercase;
    letter-spacing: 0.3px;
    padding: 9px;
  }
  nav button {
    background: #1b1e20;
    border: 1px solid #373d41;
    border-radius: 4px;
  }
  nav button:hover:enabled {
    border-color: #888;
  }
  nav button:disabled {
    opacity: 0.48;
    cursor: default;
  }
  button.primary {
    background: var(--accent);
    color: #111;
    border-color: var(--accent);
  }
  button[aria-pressed='true'] {
    color: #ff9567;
    background: #2a1c16;
    border-color: #ad522a;
  }
  details {
    margin-left: auto;
    position: relative;
  }
  summary {
    color: var(--dim);
    padding-inline: 2px;
  }
  details div {
    position: absolute;
    bottom: 100%;
    right: 0;
    display: grid;
    padding: 6px;
    gap: 3px;
    background: #121416;
    border: 1px solid var(--line);
    box-shadow: 0 8px 25px #0006;
    z-index: 4;
  }
  details button {
    text-align: left;
    text-transform: none;
  }
  .stop {
    color: #ff9974;
  }
  @media (max-width: 1250px) {
    nav {
      gap: 4px;
      padding: 10px 7px;
    }
    nav button,
    summary {
      font-size: 11px;
      padding: 9px 6px;
    }
  }
</style>

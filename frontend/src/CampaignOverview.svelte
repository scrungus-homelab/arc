<script lang="ts">
  import type { Campaign, Overview } from './types'
  import { fmt, utc, status } from './metrics'
  let {
    campaign: c,
    data,
    edit,
    chat,
  }: {
    campaign: Campaign
    data: Overview
    edit: (action: string, c: Campaign) => void
    chat: () => void
  } = $props()
  let live = $derived(c.mode === 'subscription')
  let paused = $derived(c.desired === 'paused' && c.activity !== 'queued')
  let setup = $derived(live && paused && c.approved == null)
  let missingChecks = $derived(c.checks_editable && !c.config.checks?.length)
  let needsBudget = $derived(
    (c.capacity_status?.available ?? c.admission?.remaining ?? c.budget - c.spent) <= 0,
  )
  let discovery = $derived(c.discovery_status)
  let attention = $derived(
    c.recovery?.incidents.find((i) => i.responsible !== 'arc')?.message ??
      c.blockers[0] ??
      c.admission?.issues[0],
  )
  let latest = $derived(data.work.find((w) => w.campaign === c.name))
  let active = $derived(c.agents ?? [])
</script>

<section class="progress" aria-label="Campaign overview">
  {#if setup}
    <h2>
      {needsBudget
        ? 'Review the budget'
        : !c.config.objective
          ? 'Define the objective'
          : missingChecks
            ? 'Set up your evaluator'
            : discovery === 'pending'
              ? 'Reading repository history'
              : c.eligible
                ? 'Ready to start'
                : 'Review campaign setup'}
    </h2>
    {#if needsBudget}
      <p>Review spending and reservations before your next turn.</p>
      <button class="primary" onclick={() => edit('budget', c)}>Review token limit</button>
    {:else if missingChecks || !c.config.objective}
      <p>
        {#if !c.config.objective}
          Describe what should improve and what must stay the same.
        {:else}
          Discuss success criteria with the mastermind or add your own checks.
        {/if}
        Review the proposed changes before saving.
      </p>
      <button class="primary" onclick={chat}>Open setup chat</button>
      <button onclick={() => edit('configure', c)}>
        {!c.config.objective ? 'Edit objective' : 'Add checks'}
      </button>
    {:else}
      <p>
        {c.eligible
          ? 'Check the objective and limits, then select Start.'
          : (attention ?? 'Review the requirements before starting.')}
      </p>
      <button onclick={chat}>Discuss setup</button>
    {/if}
    <ul class="steps">
      <li class={{ done: !!c.config.objective }}>
        Objective <span>{c.config.objective ? 'Saved' : 'Needed'}</span>
      </li>
      <li class={{ done: !missingChecks }}>
        Evaluator <span>
          {missingChecks ? 'Checks needed' : c.checks_editable ? 'Checks saved' : 'Registered'}
        </span>
      </li>
      <li class={{ done: !needsBudget }}>Budget <span>{fmt(c.budget)} tokens</span></li>
    </ul>
  {:else}
    <h2>
      {attention
        ? 'Action required'
        : c.activity === 'queued'
          ? 'Start queued'
          : active.length
            ? 'Work in progress'
            : status(c)}
    </h2>
    {#if attention}<p>{attention}</p>{/if}
    {#if live}<button class="primary" onclick={chat}>Chat with the mastermind</button>{/if}
    {#each active as agent (agent.agent)}
      <article>
        <strong>{agent.role}</strong> · {agent.cancelling ? 'Draining' : agent.state}
        {#if agent.task}<p>{agent.task}</p>{/if}
        <small>{agent.elapsed_seconds}s · {fmt(agent.reserved_tokens)} tokens reserved</small>
      </article>
    {:else}
      {#if c.capacity_status?.waiting}<p>{c.capacity_status.waiting}</p>{/if}
    {/each}
    {#if latest}
      <article>
        <strong>Recent trial · {latest.state}</strong><small>{utc(latest.created)} UTC</small>
        {#if latest.evidence && /^[a-f0-9]{64}$/.test(latest.evidence)}<a
            href={'/receipts/' + latest.evidence}
          >
            View receipt ↗
          </a>{/if}
      </article>
    {/if}
  {/if}
  {#if c.github_project}
    <article>
      <strong>Repository history</strong>
      {#if !c.github_project.head}
        <p>Empty repository. Set a check for the first file ARC should create.</p>
      {:else if discovery === 'pending'}
        <p role="status">Indexing documents and recent commits…</p>
      {:else if discovery === 'complete'}
        <p>{fmt(c.discovery?.leads ?? 0)} unverified leads imported.</p>
        {#if c.discovery?.scope?.files != null}<small>
            {fmt(c.discovery.scope.files)} text paths · {fmt(c.discovery.scope.documents ?? 0)} documents
            · {fmt(c.discovery.scope.commits ?? 0)} commit subjects
          </small>{/if}
      {:else if paused}
        <p>
          {discovery === 'failed'
            ? 'Discovery failed. Check GitHub App access and retry.'
            : 'Index this revision and recent commits without spending model tokens.'}
        </p>
        <button onclick={() => edit('discover', c)}>Discover repository</button>
      {:else}<p>History has not been imported.</p>{/if}
    </article>
  {/if}
</section>

<style>
  .progress {
    padding: clamp(16px, 2vw, 32px);
    overflow: auto;
    flex: 1;
    line-height: 1.55;
    overflow-wrap: anywhere;
  }
  h2 {
    font:
      600 22px/1.3 Inter,
      sans-serif;
    margin: 0 0 12px;
  }
  h2::first-letter {
    text-transform: uppercase;
  }
  p {
    font:
      14px/1.55 Inter,
      sans-serif;
    margin: 8px 0 14px;
    color: #c6c8ca;
  }
  article,
  .steps {
    margin: 20px 0 0;
    padding: 15px 0 0;
    border-top: 1px solid #303336;
  }
  article strong {
    text-transform: capitalize;
  }
  small {
    color: var(--dim);
    display: block;
    font-size: 12px;
    margin: 6px 0;
  }
  button {
    padding: 9px 13px;
    margin: 3px 7px 3px 0;
    cursor: pointer;
  }
  button.primary {
    background: var(--accent);
    color: var(--black);
    border-color: var(--accent);
    font-weight: 600;
  }
  button:hover {
    border-color: #eee;
  }
  button.primary:hover {
    background: #ff864f;
  }
  li {
    display: flex;
    align-items: baseline;
    gap: 10px;
    padding: 7px 0;
  }
  li:before {
    content: '○';
    color: var(--yellow);
  }
  li.done:before {
    content: '✓';
    color: var(--green);
  }
  li span {
    color: var(--dim);
    margin-left: auto;
  }
</style>

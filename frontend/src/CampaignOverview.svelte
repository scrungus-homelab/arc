<script lang="ts">
  import type { Campaign, ResearchRecord } from './types'
  import { openResearch } from './operations.js'
  import { fmt, finished, status, usage } from './metrics'
  let {
    campaign: c,
    edit,
    chat,
  }: {
    campaign: Campaign
    edit: (action: string, c: Campaign) => void
    chat: () => void
  } = $props()
  let focus = $derived(c.agenda?.goals.find((g) => g.status === 'active'))
  let queued = $derived(c.agenda?.goals.filter((g) => g.status === 'queued') ?? [])
  let live = $derived(c.mode === 'subscription')
  let paused = $derived(c.desired === 'paused' && c.activity !== 'queued')
  let active = $derived(c.agents ?? [])
  let briefing = $derived(c.briefing)
  let results = $derived(briefing?.results ?? [])
  let recent = $derived(briefing?.recent ?? [])
  let setup = $derived(
    live &&
      paused &&
      !finished(c) &&
      c.approved == null &&
      !recent.some((r) => ['decision', 'report', 'briefing'].includes(r.kind)) &&
      !results.length,
  )
  let role = $state<'mastermind' | 'analist'>('mastermind')
  let account = $derived(briefing?.[role])
  let latest = $derived(role === 'mastermind' ? briefing?.latest_decision : briefing?.latest_review)
  let conclusion = $derived(
    account?.kind === 'conclusion' ? account : results.find((r) => r.kind === 'conclusion'),
  )
  let headline = $derived(
    account?.kind === 'briefing'
      ? account.title
      : role === 'analist'
        ? 'Evidence review'
        : finished(c) && conclusion
          ? 'Why research stopped'
          : (results[0]?.title ?? (active.length ? 'Work in progress' : status(c))),
  )
  let message = $derived(
    role === 'mastermind' && finished(c) && conclusion && account?.kind !== 'briefing'
      ? conclusion
      : account,
  )
  const open = (record: ResearchRecord) => openResearch(c, { record: record.id })
  const when = (r: ResearchRecord) =>
    new Date(r.created).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  const short = (s: string) => (s.length > 240 ? s.slice(0, 237) + '…' : s)
  const label = (r: ResearchRecord) =>
    r.kind === 'report' || (r.kind === 'decision' && r.status === 'finished')
      ? short(r.body || r.title)
      : r.kind === 'conclusion'
        ? 'Recommended stopping'
        : r.kind === 'acceptance'
          ? 'Accepted the change on the research branch'
          : r.title
  let cost = $derived(usage(c))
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
</script>

<section class="progress" aria-label="Campaign overview">
  <div class="heading"><strong>{c.name}</strong><span>{status(c)}</span></div>
  <h2>Mission</h2>
  <p class="goal">{c.config.objective || 'Mission pending review'}</p>
  {#if c.agenda}
    {#if c.agenda.waiting && c.desired === 'running'}
      <h2>{c.agenda.waiting.missing_evaluator ? 'Evaluator needed' : 'Choose the next step'}</h2>
      {#if c.agenda.waiting.missing_evaluator}
        <p>{c.agenda.waiting.missing_evaluator}</p>
      {/if}
      <p>{c.agenda.waiting.reason}</p>
      <p>{c.agenda.waiting.question} {c.agenda.waiting.options}</p>
      <button class="primary direction" onclick={chat}>
        {c.agenda.waiting.missing_evaluator ? 'Plan evaluator in chat' : 'Discuss in chat'}
      </button>
    {/if}
    {#if c.agenda.legacy && paused}
      {#if c.agenda.conclusion}
        <button class="link" onclick={() => openResearch(c, { record: c.agenda?.conclusion })}>
          Previous recommendation ↗
        </button>
      {:else if c.agenda.legacy === 'ambiguous'}
        <p>Review the previous outcome before starting more work.</p>
      {/if}
      <button onclick={() => edit('configure', c)}>Review mission</button>
    {/if}
    {#if focus && focus.title !== c.config.objective}
      <h2>Working toward</h2>
      <p>{focus.title}</p>
      {#if focus.criterion}<p>{focus.criterion}</p>{/if}
      {#if c.agenda.history[0]?.goal === focus.id && c.agenda.history[0].decision}
        <p>Next decision · {c.agenda.history[0].decision}</p>
      {/if}
    {/if}
    {#if queued.length}
      <h2>Up next</h2>
      {#each queued as g (g.id)}<p>{g.title}</p>{/each}
    {/if}
    {#if c.agenda.history.length > 1}
      <details>
        <summary>Goal history</summary>
        {#each c.agenda.history as h (h.id)}
          <p>{h.status} · {h.title}</p>
          {#if h.reason}<small>{h.reason}</small>{/if}
          {#each h.evidence ?? [] as id}
            <button class="link" onclick={() => openResearch(c, { record: id })}>
              Evidence #{id} ↗
            </button>
          {/each}
        {/each}
      </details>
    {/if}
  {/if}
  {#if setup}
    <h2>
      {needsBudget
        ? 'Review the budget'
        : !c.config.objective
          ? 'Define the mission'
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
        {!c.config.objective ? 'Edit mission' : 'Add checks'}
      </button>
    {:else}
      <p>
        {c.eligible
          ? 'Check the mission and limits, then select Start.'
          : (attention ?? 'Review the requirements before starting.')}
      </p>
      <button onclick={chat}>Discuss setup</button>
    {/if}
    <ul class="steps">
      <li class={{ done: !!c.config.objective }}>
        Mission <span>{c.config.objective ? 'Saved' : 'Needed'}</span>
      </li>
      <li class={{ done: !missingChecks }}>
        Evaluator <span>
          {missingChecks ? 'Checks needed' : c.checks_editable ? 'Checks saved' : 'Registered'}
        </span>
      </li>
      <li class={{ done: !needsBudget }}>Budget <span>{fmt(c.budget)} tokens</span></li>
    </ul>
  {:else}
    {#if !finished(c) && attention}
      <div class="callout">
        <strong>Action required</strong>
        <p>{attention}</p>
      </div>
    {/if}
    {#each active as agent (agent.agent)}
      <div class="working">
        <strong>{agent.role}</strong> · {agent.cancelling ? 'Draining' : agent.state} · {fmt(
          agent.elapsed_seconds,
        )}s
        {#if agent.task}<p>{agent.task}</p>{/if}
      </div>
    {:else}
      {#if !finished(c) && c.capacity_status?.waiting}<p>{c.capacity_status.waiting}</p>{/if}
    {/each}
    {#if live}
      <div class="roles" role="group" aria-label="Campaign perspective">
        <button aria-pressed={role === 'mastermind'} onclick={() => (role = 'mastermind')}>
          Mastermind
        </button>
        <button aria-pressed={role === 'analist'} onclick={() => (role = 'analist')}>
          Analist
        </button>
        {#if latest || message}<small>{when((latest ?? message)!)}</small>{/if}
      </div>
    {/if}
    {#if role === 'analist' && !account}
      <h2>Awaiting an Analist review</h2>
      <p>No independent assessment has been recorded yet.</p>
    {:else}
      {#if latest}
        <h2>{role === 'mastermind' ? 'Latest decision' : 'Latest review'}</h2>
        <p class="assessment">{latest.body}</p>
        <button class="link" onclick={() => open(latest)}>View latest record ↗</button>
        {#if message}
          <small>Last assessment · {when(message)}</small>
        {/if}
      {/if}
      <h2>{headline}</h2>
      {#if message?.body}
        <p class="assessment">{message.body}</p>
        <button class="link" onclick={() => open(message)}>View record and sources ↗</button>
        {#if message.details?.base && c.upstream?.research && message.details.base !== c.upstream.research}
          <small class="warn">Research revision changed since this assessment</small>
        {:else if results.some((r) => r.id > message.id && r.kind !== 'conclusion')}
          <small class="warn">New results since this assessment</small>
        {/if}
      {:else if finished(c)}
        <p>{conclusion?.body || 'No stopping explanation was recorded.'}</p>
      {:else if !results.length}
        <p>
          {c.activity === 'queued'
            ? 'Waiting for a slot to start.'
            : 'No research results recorded yet.'}
        </p>
      {/if}
      {#each results
        .filter((r) => r.id !== message?.id && r.kind !== 'conclusion')
        .slice(0, 3) as result (result.id)}
        <button class="result" onclick={() => open(result)}>
          <span>{label(result)}</span><b>↗</b>
        </button>
      {/each}
      {#if message?.details?.next_step}
        <div class="callout">
          <strong>
            {latest
              ? 'Earlier recommendation'
              : role === 'analist'
                ? 'What to verify'
                : 'Recommendation'}
          </strong>
          <p>{message.details.next_step}</p>
        </div>
      {/if}
    {/if}
    {#if briefing?.analist?.details?.concern}
      <div class="callout concern">
        <strong>Analist concern · {when(briefing.analist)}</strong>
        <p>{briefing.analist.details.concern}</p>
      </div>
    {/if}
    <div class="heading activity">
      <b>Recent work</b><button class="link" onclick={() => openResearch(c, { tab: 'activity' })}>
        All activity →
      </button>
    </div>
    {#each recent.slice(0, 4) as entry (entry.id)}
      <button class="event" onclick={() => open(entry)}>
        <small>{when(entry)}</small><span><b>{entry.author}</b> {label(entry)}</span>
      </button>
    {:else}<small>No recent research activity.</small>{/each}
    {#if needsBudget && live}
      <div class="callout">
        <strong>
          {cost.excess ? fmt(cost.excess) + ' tokens over limit' : 'No tokens available'}
        </strong>
        <p>
          Saved answers are available. New replies need budget. Actual turn usage can exceed the
          reservation.
        </p>
        {#if paused}<button onclick={() => edit('budget', c)}>Review token limit</button>{/if}
      </div>
    {/if}
  {/if}
  {#if c.github_project && (setup || (discovery !== 'complete' && !finished(c)))}
    <article>
      <strong>Repository history</strong>
      {#if !c.github_project.head}
        <p>Empty repository. Set a check for the first file ARC should create.</p>
      {:else if discovery === 'pending'}
        <p role="status">Indexing documents and recent commits…</p>
      {:else if discovery === 'complete'}
        <p>
          Repository indexed · {fmt(c.discovery?.leads ?? 0)} unverified leads. {c.discovery
            ?.commissioned
            ? 'Analist review requested.'
            : 'Review has not been queued yet.'}
        </p>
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
  .direction {
    margin-bottom: 1rem;
  }
  .progress h2 {
    margin-top: 0.5rem;
  }
  .heading,
  .roles,
  .result,
  .event {
    display: flex;
    gap: 12px;
    align-items: center;
  }
  .heading {
    justify-content: space-between;
    font:
      600 20px 'IBM Plex Mono',
      monospace;
  }
  .heading span,
  .working strong,
  .event b {
    text-transform: capitalize;
  }
  .heading span {
    font-size: 12px;
    color: var(--dim);
  }
  .roles {
    border-bottom: 1px solid var(--line);
    margin: 12px 0 20px;
    flex-wrap: wrap;
    gap: 6px 15px;
  }
  .roles button,
  .link,
  .event,
  .result {
    margin: 0;
    padding: 8px 0;
    background: transparent;
    border: none;
    letter-spacing: 0;
    text-transform: none;
    font:
      500 14px/1.5 Inter,
      sans-serif;
  }
  .roles button {
    border-bottom: 2px solid transparent;
    color: var(--dim);
  }
  .roles small {
    margin-left: auto;
  }
  .roles [aria-pressed='true'],
  .link,
  .result b {
    color: #ff9567;
    border-color: var(--accent);
  }
  .progress .link {
    font:
      12px 'IBM Plex Mono',
      monospace;
    padding: 4px 0;
  }
  .heading.activity {
    font-size: 13px;
    margin: 22px 0 6px;
  }
  .callout {
    padding: 12px 15px;
    margin-top: 15px;
    background: #1b1e20;
    border-left: 2px solid var(--accent);
  }
  .callout.concern {
    border-color: var(--yellow);
  }
  .callout p,
  .working p {
    margin: 4px 0;
  }
  .assessment {
    white-space: pre-line;
  }
  .event,
  .result {
    text-align: left;
    white-space: normal;
    width: 100%;
    justify-content: space-between;
    color: #c3c8cb;
  }
  .event {
    align-items: baseline;
    justify-content: start;
    padding: 5px 0;
    font-size: 13px;
  }
  .event small {
    flex: 0 0 92px;
    font-size: 11px;
    margin: 0;
  }
  .event b {
    font-weight: 600;
    margin-right: 5px;
    color: var(--white);
  }
  .result {
    border-bottom: 1px solid var(--line);
  }
  .event:hover,
  .result:hover,
  .link:hover {
    color: white;
    background: #1b1e20;
  }
  .working {
    margin: 5px 0;
    color: #ffae87;
    font-size: 13px;
  }
  .goal {
    margin: 8px 0 19px;
  }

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
    list-style: none;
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
    white-space: nowrap;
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

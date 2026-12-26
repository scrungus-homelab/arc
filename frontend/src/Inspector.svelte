<script lang="ts">
  import type { Campaign, Gpu } from './types'
  import PackageReview from './PackageReview.svelte'
  import { status as campaignStatus, usage, utc } from './metrics'
  import './inspector.css'
  import { request } from './session'

  let pendingTool = $state('')
  let toolFeedback = $state('')
  async function updateTools(build: string, previous?: number) {
    if (!toolkit || pendingTool) return
    if (
      previous &&
      !window.confirm(
        'Use generation ' + previous + ' for future jobs? Running jobs keep their current tools.',
      )
    )
      return
    pendingTool = build
    const campaign = c.name
    toolFeedback = ''
    try {
      const response = await request('/api', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
        body: JSON.stringify({
          name: c.name,
          revision: c.revision,
          request: crypto.randomUUID(),
          epoch: toolkit.epoch,
          action: previous ? 'rollback-environment' : 'retry-environment',
          build,
        }),
        signal: AbortSignal.timeout(15000),
      })
      if (!response.ok) throw Error((await response.json()).error || 'Could not update tools.')
      if (c.name === campaign)
        toolFeedback = previous ? 'Restored tools for future jobs.' : 'Retry queued.'
    } catch (error) {
      if (c.name === campaign)
        toolFeedback = error instanceof Error ? error.message : 'Check the latest build status.'
    } finally {
      pendingTool = ''
    }
  }

  let {
    campaign: c,
    fixtures,
    gpu,
  }: {
    campaign: Campaign
    fixtures: boolean
    gpu: Gpu[]
  } = $props()

  const fmt = new Intl.NumberFormat('en-GB').format
  const countLabel = (n: number, label: string) => fmt(n) + ' ' + label + (n === 1 ? '' : 's')
  const date = (value: string) => new Date(value).toLocaleString()
  const sha = (value: unknown): value is string =>
    typeof value === 'string' && /^[a-f0-9]{40}$/.test(value)
  const digest = (value: unknown): value is string =>
    typeof value === 'string' && /^[a-f0-9]{64}$/.test(value)

  let copied = $state('')
  let fallback = $state('')
  async function copyOperation(id: string) {
    copied = fallback = ''
    try {
      await navigator.clipboard.writeText(id)
      copied = id
    } catch {
      fallback = id
    }
  }

  let policy = $derived(c.execution_policy)
  let live = $derived(c.mode === 'subscription')
  let testUnits = $derived(c.mode === 'fixture' || c.synthetic)
  let blocked = $derived(c.blockers.length > 0)
  let status = $derived(campaignStatus(c))
  let canStart = $derived(
    c.desired === 'paused' && !blocked && ((c.mode === 'fixture' && fixtures) || c.eligible),
  )
  let spend = $derived(usage(c))
  let remaining = $derived(
    spend.limit == null || c.spent == null
      ? null
      : spend.excess
        ? -spend.excess
        : (c.capacity_status?.available ?? spend.limit - c.spent),
  )
  let required = $derived(c.admission?.required)
  let paused = $derived(c.desired === 'paused' && c.activity !== 'queued')
  let incidents = $derived(c.recovery?.incidents ?? [])
  let actions = $derived(incidents.filter((i) => i.responsible !== 'arc'))
  let available = $derived(c.admission?.remaining ?? remaining)
  let missing = $derived(
    paused && !canStart && required != null && available != null
      ? Math.max(0, required - available)
      : 0,
  )
  let issues = $derived(
    paused && !canStart ? [...new Set([...c.blockers, ...(c.admission?.issues ?? [])])] : [],
  )
  let needsAction = $derived(
    c.desired !== 'stopped' &&
      status !== 'completed' &&
      (actions.length > 0 ||
        issues.length > 0 ||
        missing > 0 ||
        (paused && !canStart && !incidents.length)),
  )
  let jobs = $derived(gpu.filter((job) => job.campaign === c.name))
  let history = $derived(Object.entries(c.history_counts ?? {}))
  let capacity = $derived(c.capacity_status)
  let toolkit = $derived(c.toolkit)
  let latestBuild = $derived(toolkit?.builds[0])
  let resources = $derived(Object.entries(c.capacity?.effective ?? {}))
  let upstream = $derived(c.upstream)
  let draft = $derived(c.proposal)
  let created = $derived(draft?.action === 'draft-opened')
  let pr = $derived(draft?.url?.match(/\/pull\/([1-9][0-9]*)$/)?.[1])
  let benchmark = $derived(c.benchmark)
  let repo = $derived(
    /^[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+$/.test(c.repository) &&
      !['.', '..'].includes(c.repository.split('/')[1] ?? '')
      ? 'https://github.com/' + c.repository + '/'
      : '',
  )
  let checkPackage = $derived(
    live &&
      !fixtures &&
      c.desired !== 'stopped' &&
      !!repo &&
      !!(c.github_project || c.key_registered) &&
      sha(c.package),
  )
</script>

{#snippet github(label: string, path: string)}
  {#if repo}
    <a href={repo + path} target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">
      {label} ↗
    </a>
  {/if}
{/snippet}

<aside class="inspector" aria-label="Selected campaign details">
  {#key c.name}
    <div class="inspection">
      <header>
        <div class="identity">
          <h2>{c.name}</h2>
          <span class="badge" data-state={status}>{status}</span>
        </div>
        <span class="runtime">
          {live ? 'Codex subscription' : c.mode}
        </span>
        <div class="revision">
          {#if repo}{@render github(c.repository, '')}{:else}{c.repository}{/if}
        </div>
      </header>

      {#if needsAction}
        <section class="restrictions" id="campaign-restrictions">
          <h3>Action required</h3>
          {#each actions as issue (issue.id)}
            <p>
              {issue.responsible === 'admin' ? 'Contact an administrator. ' : ''}{issue.message}
            </p>
          {/each}
          {#each issues as issue}
            {const operation = $derived(
              /^([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}) (.+)$/i.exec(issue),
            )}
            {#if operation}
              <p class="warning">{operation[2]}</p>
              <p>Ask an administrator to check this operation and its usage before resuming.</p>
              <button type="button" onclick={() => copyOperation(operation[1])}>
                {copied === operation[1] ? 'Operation ID copied' : 'Copy operation ID'}
              </button>
              {#if fallback === operation[1]}<code>{operation[1]}</code>{/if}
            {:else}
              <p class="warning">
                {issue}
                {#if /receipt/i.test(issue)}Ask an administrator to reconcile the usage.
                {:else if !c.admission?.issues.includes(issue)}
                  {#if /model|objective|evaluator|resources/i.test(issue) && !issue.includes('Configure')}Check
                    the settings in Configure.
                  {:else if /repository access/i.test(issue)}Restore access to the repository.
                  {:else if /operation|in progress/i.test(issue)}Wait for completion before
                    starting.
                  {:else if /allowance|budget/i.test(issue)}
                    {#if !missing}Use Configure → Budget to update the limit.{/if}
                  {:else if !issue.includes('Configure')}Ask an administrator to review the
                    campaign.
                  {/if}
                {/if}
              </p>
            {/if}
          {/each}
          {#if missing > 0}
            <p class="warning">
              Use Configure → Budget to add at least {fmt(missing)}
              {missing === 1 ? 'token' : 'tokens'} to fund the next turn.
            </p>
          {:else if !actions.length && !issues.length}
            <p>
              {live
                ? 'Refresh the dashboard to recheck eligibility.'
                : 'Ask an administrator to enable fixtures.'}
            </p>
          {/if}
        </section>
      {/if}

      {#if capacity}
        <section class="research-capacity" aria-label="Research capacity">
          <h3>Research capacity</h3>
          <div>
            <strong>{capacity.inference.occupied} / {capacity.inference.effective}</strong> slots
            occupied · limit {capacity.inference.configured === 'auto'
              ? 'Auto'
              : capacity.inference.configured}
          </div>
          <div>
            {fmt(capacity.reserved)} reserved{#if capacity.chat_reserved}
              · {fmt(capacity.chat_reserved)} for chat · {fmt(capacity.research_reserved ?? 0)} for research{/if}
          </div>
          <div>
            Evaluations · {capacity.evaluations.running} running · {capacity.evaluations.queued} queued
          </div>
          {#if capacity.waiting}<p>{capacity.waiting}</p>{/if}
          {#each c.agents ?? [] as agent (agent.agent)}
            <article>
              <strong>{agent.role === 'grade' ? 'Evaluation' : agent.role}</strong> · {agent.cancelling
                ? 'Draining'
                : agent.state} · {agent.elapsed_seconds}s
              {#if agent.investigation}<div>#{agent.investigation} {agent.task}</div>{/if}
            </article>
          {/each}
        </section>
      {/if}
      <div class="specs">
        {#if c.history_counts}
          <details>
            <summary>
              Prior ARC records
              <span>
                {history
                  .slice(0, 2)
                  .map(([kind, count]) => fmt(count) + ' ' + kind)
                  .join(' · ') || 'Snapshot'}
                {#if history.length > 2}
                  · +{history.length - 2} more{/if}
              </span>
            </summary>
            {#each history as [kind, count]}
              <div>{kind} · {fmt(count)}</div>
            {/each}
            {#if c.source_digest}<div>Snapshot {c.source_digest}</div>{/if}
          </details>
        {/if}

        {#if live}
          <details>
            <summary>
              Git review
              <span>
                {!upstream
                  ? 'View branch details'
                  : upstream.observed === upstream.integrated
                    ? 'Main integrated at last check'
                    : 'View branch details'}
              </span>
            </summary>
            {#if upstream}
              <div>Last check {date(upstream.updated)}</div>
              <div>Main · {upstream.observed || 'none'}</div>
              <div>Research · {upstream.research || 'none'}</div>
              <div>Reviewed · {upstream.reviewed || 'none'}</div>
              <div>Integrated · {upstream.integrated || 'none'}</div>
              <div>Decision · {upstream.action || 'none'}</div>
              {#if sha(upstream.integrated) && sha(upstream.observed) && upstream.integrated !== upstream.observed}
                {@render github(
                  'Incoming changes',
                  'compare/' + upstream.integrated + '...' + upstream.observed,
                )}
              {/if}
              {#if sha(upstream.observed) && sha(upstream.research) && upstream.observed !== upstream.research}
                {@render github(
                  'Research changes',
                  'compare/' + upstream.observed + '...' + upstream.research,
                )}
              {/if}
            {:else}
              <p>
                Branch links show live GitHub state. ARC checks upstream on resume and before
                planning.
              </p>
            {/if}
            {#if draft && sha(draft.research)}
              <div>
                {created ? 'Draft verified' : 'Draft publication unconfirmed'} · {draft.research.slice(
                  0,
                  12,
                )} · {date(draft.created)}
              </div>
              {#if created && pr}{@render github('Review PR #' + pr, 'pull/' + pr)}{/if}
            {/if}
            {#if benchmark && sha(benchmark.main) && sha(benchmark.research)}
              <div>
                Promotion benchmark · {benchmark.state === 'finished'
                  ? benchmark.qualified
                    ? 'Qualified at completion'
                    : 'Did not qualify'
                  : benchmark.state} · {date(benchmark.updated)}
              </div>
              {@render github(
                'Benchmark comparison',
                'compare/' + benchmark.main + '...' + benchmark.research,
              )}
              {#if benchmark.state === 'finished' && digest(benchmark.evidence)}
                <a href={'/receipts/' + benchmark.evidence} download={benchmark.evidence + '.json'}>
                  Benchmark receipt
                </a>
              {/if}
            {/if}
            {#if sha(c.package)}{@render github(
                'Bound package',
                'tree/' + c.package + '/.arc',
              )}{/if}
            {@render github('Research branch', 'tree/arc/research')}
            {@render github('Open drafts in repository', 'pulls?q=is%3Apr+is%3Aopen+draft%3Atrue')}
          </details>

          {#if toolkit}
            <details class="toolkit">
              <summary>
                Campaign tools
                <span class={{ warning: toolkit.waiting > 0 || latestBuild?.state === 'failed' }}>
                  {#if toolkit.waiting}
                    {countLabel(toolkit.waiting, 'investigation')} waiting
                  {:else if latestBuild && latestBuild.state !== 'ready'}
                    Build · {latestBuild.state}
                  {:else}
                    {countLabel(toolkit.inventory.length, 'tool')} installed
                  {/if}
                </span>
              </summary>
              <div>
                {#if toolkit.epoch}
                  <strong class="ok">Generation {toolkit.epoch}</strong> · {toolkit.inventory.join(
                    ', ',
                  )}
                {:else}
                  Shared tools only
                {/if}
              </div>
              {#each toolkit.builds as build}
                <div>
                  <strong class={{ warning: build.state === 'failed' }}>{build.state}</strong>
                  · {build.requirements.join(', ')}
                  {#if build.remedy}<p>{build.remedy}</p>{/if}
                  {#if build.id && (build.retry || build.previous) && !fixtures && c.desired !== 'stopped'}
                    <button
                      disabled={!!pendingTool}
                      onclick={() => updateTools(build.id!, build.previous)}
                    >
                      {build.previous ? 'Restore generation ' + build.previous : 'Retry build'}
                    </button>
                  {/if}
                </div>
              {/each}
              {#if toolFeedback}<p role="status">{toolFeedback}</p>{/if}
              {#if toolkit.waiting}
                <p>
                  Waiting work uses no research slots or tokens. Other investigations can continue.
                </p>
              {/if}
            </details>
          {/if}

          {#if resources.length || jobs.length}
            <details>
              <summary>
                Evaluator resources
                <span>
                  {countLabel(resources.length, 'limit')} · {countLabel(jobs.length, 'GPU job')}
                </span>
              </summary>
              {#each resources as [name, value]}
                <div>
                  {name} · requested {c.config.resources?.[name] ?? 'default'} · effective {value} · reviewed
                  {c.capacity?.ceiling[name]}
                </div>
              {/each}
              {#each jobs as job}
                <div>
                  GPU{job.part != null ? ' batch ' + job.part : ''} · {job.phase} ·
                  {job.wait_seconds == null ? 'wait unknown' : 'queue ' + job.wait_seconds + 's'} ·
                  {date(job.observed)} · {job.job_uid || 'UID unavailable'}
                  {#if job.reason}<div>Reason · {job.reason}</div>{/if}
                  {#if digest(job.receipt)}<a href={'/receipts/' + job.receipt}>
                      Trial receipt
                    </a>{/if}
                </div>
              {/each}
            </details>
          {:else}
            <section>
              <h3>Evaluator resources</h3>
              None reported
            </section>
          {/if}
          <section>
            <h3>Repository access</h3>
            {#if c.github_project || c.key_registered}
              <span>GitHub App · {c.repository}</span>
            {:else}
              <span class="warning">Verify GitHub App access to {c.repository}.</span>
            {/if}
          </section>
          {#if policy}
            <details>
              <summary>Research settings · v{policy.policy_version}</summary>
              <div>Research branch · {policy.branch}</div>
              <div>
                Concurrent turns · {policy.concurrency === 'auto' ? 'Auto' : policy.concurrency}
              </div>
              <div>Independent tasks can run while a candidate is graded.</div>
              <div>
                Experimental checks are advisory. Promotion requires both the Analist and
                Mastermind.
              </div>
              {#if policy.measurements < Number.MAX_SAFE_INTEGER}
                <div>Measurements per approval · {fmt(policy.measurements)}</div>
              {/if}
              {#if policy.methodology_turns < Number.MAX_SAFE_INTEGER}
                <div>Methodology turns per approval · {fmt(policy.methodology_turns)}</div>
              {/if}
              {#if policy.require_nomination}
                <div>The Mastermind must nominate candidates for primary grading.</div>
              {/if}
              <div>
                Editable files · {policy.paths[0] === '**'
                  ? 'Selected automatically per task'
                  : policy.paths.join(', ')}
              </div>
              {#each Object.entries(policy.agent_models ?? {}) as [role, profile]}
                <div>
                  {role[0].toUpperCase() + role.slice(1)} · {profile.model || 'Model unset'} · {profile.effort}
                  reasoning
                </div>
              {/each}
              <div>Turn timeout · {policy.timeout}s</div>
              <div>
                Evaluator limits · {policy.resources.cpu_milli / 1000} CPU / {policy.resources
                  .memory_mib} MiB / {policy.resources.deadline}s
              </div>
            </details>
          {/if}
        {/if}
      </div>

      {#key JSON.stringify([c.name, c.repository, c.package, checkPackage])}
        <PackageReview name={c.name} pin={c.package} {repo} enabled={checkPackage}>
          {#each c.blockers as blocker}
            <div>{blocker}</div>
          {/each}
          {#if repo && sha(c.package)}<div>
              Registered commit · {@render github(c.package.slice(0, 8), 'commit/' + c.package)}
            </div>{/if}
          {#if c.recovery?.incidents.length}
            {#each c.recovery.incidents as issue (issue.id)}
              <div class="incident">
                <strong class={{ warning: issue.responsible !== 'arc' }}>
                  {issue.responsible === 'arc'
                    ? 'ARC'
                    : issue.responsible === 'owner'
                      ? 'Your action'
                      : 'Administrator'}
                </strong>
                · {issue.message}
                <div>Since {utc(issue.since)} UTC · Checked {utc(issue.checked)} UTC</div>
                {#if issue.next_check}<div>Next check {utc(issue.next_check)} UTC</div>{/if}
                {#if issue.delivery}<div>
                    Alert #{issue.id} · {issue.delivery === 'unavailable'
                      ? 'Delivery unavailable'
                      : issue.delivery}
                  </div>{/if}
              </div>
            {/each}
            {#if c.recovery.auto_resume}<div>ARC will continue when all checks pass.</div>{/if}
          {:else if c.activity === 'queued'}
            <div>Waiting for the active campaign on this repository to finish or pause.</div>
          {:else if c.activity === 'retrying'}
            <div>
              Waiting to retry after a failed turn. Recorded usage counts toward the budget.
            </div>
          {:else}
            <div>{c.approved != null ? 'Approved' : 'Unapproved'} · activity {c.activity}</div>
          {/if}
          {#if c.discovery_status === 'complete'}
            <p>
              {fmt(c.discovery?.leads ?? 0)} historical leads imported.
            </p>
            {#if c.discovery?.scope?.files != null}
              <p>
                {fmt(c.discovery.scope.files)} text paths · {fmt(c.discovery.scope.documents ?? 0)} documents
                · {fmt(c.discovery.scope.commits ?? 0)} recent commits
              </p>
            {/if}
          {/if}
          {#if c.unknowns || c.waived_unknowns}
            <div>
              {countLabel(c.unknowns ?? 0, 'unknown receipt')} · {countLabel(
                c.waived_unknowns ?? 0,
                'historical waiver',
              )}
            </div>
          {/if}
        </PackageReview>
      {/key}
    </div>
  {/key}
</aside>

<script lang="ts">
  import type { Campaign, Gpu } from './types'
  import PackageReview from './PackageReview.svelte'
  import { status as campaignStatus, usage, utc } from './metrics'
  import './inspector.css'

  let {
    campaign: c,
    fixtures,
    gpu,
    onedit,
    onresearch,
  }: {
    campaign: Campaign
    fixtures: boolean
    gpu: Gpu[]
    onedit: (action: string, c: Campaign) => void
    onresearch: (c: Campaign) => void
  } = $props()

  const fmt = new Intl.NumberFormat('en-GB').format
  const countLabel = (n: number, label: string) => fmt(n) + ' ' + label + (n === 1 ? '' : 's')
  const date = (value: string) => new Date(value).toLocaleString()
  const sha = (value: unknown): value is string =>
    typeof value === 'string' && /^[a-f0-9]{40}$/.test(value)
  const digest = (value: unknown): value is string =>
    typeof value === 'string' && /^[a-f0-9]{64}$/.test(value)

  let policy = $derived(c.execution_policy)
  let live = $derived(c.mode === 'subscription')
  let testUnits = $derived(c.mode === 'fixture' || c.synthetic)
  let blocked = $derived(c.blockers.length > 0)
  let status = $derived(campaignStatus(c))
  let canStart = $derived(
    c.desired === 'paused' && !blocked && ((c.mode === 'fixture' && fixtures) || c.eligible),
  )
  let spend = $derived(usage(c))
  let remaining = $derived(spend.limit == null || c.spent == null ? null : spend.limit - c.spent)
  let required = $derived(c.admission?.required)
  let jobs = $derived(gpu.filter((job) => job.campaign === c.name))
  let history = $derived(Object.entries(c.history_counts ?? {}))
  let capacity = $derived(c.capacity_status)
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
          {c.mode} · {c.recovery ? c.activity.replaceAll('_', ' ') : 'desired ' + c.desired}
        </span>
        <div class="revision">
          {c.repository} · {c.package
            ? 'rev ' + c.package
            : c.github_project
              ? 'Empty starting point'
              : 'Unbound'}
        </div>
      </header>

      <section>
        <h3>Research objective</h3>
        <p>{c.config.objective || 'Objective pending review'}</p>
      </section>

      <dl class="allowance">
        <div>
          <dt>{testUnits ? 'Test units' : 'Token consumption'} &amp; allowance</dt>
          <dd class={{ over: spend.excess > 0 }}>
            {c.spent == null ? '—' : fmt(c.spent)} / {spend.limit == null ? '—' : fmt(spend.limit)}
            {#if spend.label}({spend.label}){/if}
          </dd>
          {#if c.ceiling != null && c.ceiling < c.budget}<small>
              Reviewed allowance limits this campaign. Raising it requires a separate review.
            </small>{/if}
        </div>
        <div>
          <dt>{remaining != null && remaining < 0 ? 'Over limit' : 'Remaining'}</dt>
          <dd class={{ over: spend.excess > 0 }}>
            {remaining == null ? '—' : fmt(Math.abs(remaining))}
            {testUnits ? 'units' : 'tokens'}
          </dd>
          {#if live && required != null}<small>{fmt(required)} required for two turns</small>{/if}
        </div>
      </dl>

      {#if capacity}
        <section class="research-capacity" aria-label="Research capacity">
          <h3>Research capacity</h3>
          <div>
            <strong>{capacity.inference.occupied} / {capacity.inference.effective}</strong> slots
            occupied · limit {capacity.inference.configured === 'auto'
              ? 'Auto'
              : capacity.inference.configured}
          </div>
          <div>{fmt(capacity.available)} tokens available · {fmt(capacity.reserved)} reserved</div>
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
              Imported history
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
        {:else}
          <section>
            <h3>Imported history</h3>
            None recorded
          </section>
        {/if}

        {#if live}
          <details>
            <summary>
              Git review &amp; pending
              <span>
                {!upstream
                  ? 'No upstream check recorded'
                  : upstream.observed === upstream.integrated
                    ? 'Main integrated at last check'
                    : 'Pending changes on main'}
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
            {#if c.github_project || c.github_app}
              <h3>Repository access</h3>
              <span>GitHub App · {c.repository}</span>
              {#if policy}
                <details>
                  <summary>Automatic execution policy</summary>
                  <div>Publish to {policy.branch}</div>
                  <div>
                    Editable files · {policy.paths[0] === '**'
                      ? 'Project text files except hidden paths'
                      : policy.paths.join(', ')}
                  </div>
                  <div>Reasoning · {policy.effort} director / {policy.worker_effort} worker</div>
                  <div>Turn timeout · {policy.timeout}s</div>
                  <div>
                    Evaluator limits · {policy.resources.cpu_milli / 1000} CPU / {policy.resources
                      .memory_mib} MiB / {policy.resources.deadline}s
                  </div>
                </details>
              {/if}
            {:else}
              <h3>Repository key status</h3>
              <span class={c.key_registered ? 'ok' : 'warning'}>
                Repository key {c.key_registered ? 'mounted' : 'required'}
              </span>
            {/if}
          </section>
        {/if}
      </div>

      <section class="restrictions" id="campaign-restrictions">
        <h3>
          {c.recovery?.incidents.length ? 'Campaign recovery' : 'Execution restrictions & warnings'}
        </h3>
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
          <div>Waiting to retry after a failed turn. Recorded usage counts toward the budget.</div>
        {:else if policy?.portable}
          <div>
            Accepted changes go to arc/research. Start or resume to continue within your budget.
          </div>
        {:else}
          <div>{c.approved != null ? 'Approved' : 'Unapproved'} · activity {c.activity}</div>
        {/if}
        {#each c.recovery ? [] : c.blockers as msg}<p class="warning">{msg}</p>{/each}
        {#if c.unknowns || c.waived_unknowns}
          <div>
            {countLabel(c.unknowns ?? 0, 'unknown receipt')} · {countLabel(
              c.waived_unknowns ?? 0,
              'historical waiver',
            )}
          </div>
        {/if}
        {#if live && c.github_project && c.desired === 'paused' && c.activity !== 'queued'}
          <div class="setup-guide">
            <strong>Campaign setup</strong>
            {#if !c.github_project.head}
              <p>
                Empty repository. Start with an objective and a check for a file ARC should create.
              </p>
            {:else if c.discovery_status === 'pending'}
              <p>Discovering repository structure, documents and recent commits…</p>
            {:else if c.discovery_status === 'complete'}
              <p>
                {fmt(c.discovery?.leads ?? 0)} historical leads imported. The analist can review them
                after start.
              </p>
              {#if c.discovery?.scope?.files != null}
                <p>
                  {fmt(c.discovery.scope.files)} text paths · {fmt(
                    c.discovery.scope.documents ?? 0,
                  )} documents · {fmt(c.discovery.scope.commits ?? 0)} recent commits
                </p>
              {/if}
            {:else}
              {#if c.discovery_status === 'failed'}<p class="warning">
                  Discovery failed. Check GitHub App access and retry.
                </p>{/if}
              <button type="button" onclick={() => onedit('discover', c)}>
                Discover repository
              </button>
            {/if}
            {#if policy?.portable}
              <p>
                Use chat to refine your objective, choose editable files and draft evaluator checks.
                Review them in Configure before starting.
              </p>
              <button
                type="button"
                onclick={() => {
                  onresearch(c)
                  const panel = document.getElementById('research-chat') as HTMLDetailsElement
                  if (panel) panel.open = true
                }}
              >
                Open setup chat
              </button>
            {/if}
          </div>
        {/if}
        {#if live && c.desired === 'paused' && !c.eligible}
          {#each c.admission?.issues ?? [] as issue}
            <p class="warning">{issue}</p>
          {/each}
          {#if required != null && remaining != null && remaining < required}
            <p class="warning">
              Insufficient allowance. The limit must increase by {fmt(required - remaining)} tokens to
              cover two turns{remaining < 0 ? ' and the overage' : ''}.
            </p>
          {:else if !c.blockers.length && !c.admission?.issues.length}
            <p class="warning">Start unavailable. Refresh for the latest eligibility checks.</p>
          {/if}
        {/if}
        {#if live && !fixtures && (c.github_project || (c.key_registered && sha(c.package)))}
          {#key c.name + c.package}
            <PackageReview
              name={c.name}
              pin={c.package}
              {repo}
              changed={!!upstream?.package_changed}
            />
          {/key}
        {/if}
      </section>
    </div>

    <nav aria-label="Campaign actions">
      <button type="button" class="research" data-research onclick={() => onresearch(c)}>
        <svg aria-hidden="true" width="15" height="15" viewBox="0 0 15 15">
          <path d="M5 4L10 7.5L5 11Z" stroke="currentColor" fill="none" />
        </svg>
        Research
      </button>
      {#if c.activity === 'queued'}
        <button type="button" onclick={() => onedit('pause', c)}>Cancel start</button>
      {:else if c.desired === 'running'}
        <button type="button" onclick={() => onedit('pause', c)}>Pause</button>
      {:else if c.desired !== 'stopped'}
        {#if c.recovery?.state === 'needs attention'}
          <button type="button" onclick={() => onedit('pause', c)}>Pause</button>
        {/if}
        <button
          disabled={!canStart}
          aria-describedby={!canStart ? 'campaign-restrictions' : undefined}
          title={!canStart ? 'See execution restrictions above' : undefined}
          type="button"
          onclick={() => onedit(c.approved != null ? 'resume' : 'approve', c)}
        >
          {c.approved != null ? 'Resume' : policy?.portable ? 'Start' : 'Approve and start'}
        </button>
        <button type="button" onclick={() => onedit('configure', c)}>Configure</button>
        <button type="button" onclick={() => onedit('budget', c)}>Change budget</button>
      {/if}
      {#if c.desired !== 'stopped'}
        <button type="button" class="stop" onclick={() => onedit('stop', c)}>
          Stop permanently
        </button>
      {/if}
    </nav>
  {/key}
</aside>

<script lang="ts">
  import { manageSecrets } from './environment.js'
  import { request as fetch, owner, logout, admin } from './session'
  import type { Overview } from './types'
  import { utc, fmt } from './metrics'
  let {
    data,
    stale,
    refresh,
    create,
  }: { data?: Overview; stale: boolean; refresh: () => Promise<void>; create: () => void } =
    $props()
  let f = $derived(data?.fleet)
  let p = $derived(data?.profile)
  let auth = $derived(p?.recovery)
  let blocked = $derived(data?.subscription !== 'configured')
  let pending = $state(false)
  let error = $state('')
  let metrics = $state(false)
  const messages: Record<string, string> = {
    renewing: 'Renewing the existing subscription.',
    queued: 'Session refresh queued.',
    submitted: 'Checking existing subscription.',
    account_detected: 'Codex detected the account after the refresh request. No turn was retried.',
    login_required: 'The existing session needs a new sign-in. Contact the cluster operator.',
    unavailable: 'Session refresh could not be verified.',
    blocked: 'Check the subscription journal before retrying.',
  }
  async function renew() {
    if (!auth?.allowed || pending || stale) return
    pending = true
    error = ''
    try {
      const r = await fetch('/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
        body: JSON.stringify({ request: crypto.randomUUID(), observed: auth.observed }),
      })
      if (!r.ok) throw Error()
    } catch {
      error = 'Refresh request could not be confirmed. Check current status.'
    }
    await refresh()
    pending = false
  }
</script>

<header class="mast">
  {#if owner}<button onclick={logout}>Log out · {owner}</button>{/if}
  <h1><b>A</b> ARC <span>Autonomous Research Centre</span></h1>
  <div
    hidden={!!f?.controller_ready && !stale}
    class={{ health: true, ready: !stale && f?.controller_ready }}
    role="status"
  >
    {stale
      ? 'Data stale'
      : !data
        ? 'Connecting'
        : !f
          ? 'Health unknown'
          : f.controller_ready
            ? 'Controller ready'
            : 'Tick overdue'}
  </div>
  {#if data}<button aria-expanded={metrics} onclick={() => (metrics = !metrics)}>
      Workspace
    </button>{/if}
  {#if $admin}<a class="admin" href="/_arc/admin">Admin</a>{/if}

  <button id="add" disabled={!data || stale} onclick={create}>+ New campaign</button>
</header>
{#if stale}<div role="alert" class="warning">
    Controller unavailable. Displayed data may be stale. <button onclick={() => refresh()}>
      Retry
    </button>
  </div>{/if}
{#snippet metric(name: string, value: string, detail = '', warn = false)}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (Keyboard access to metric details.) -->
  <div class={{ warn }} tabindex={detail ? 0 : undefined}>
    <dt>{name}</dt>
    <dd>{value}</dd>
    {#if detail}<span>{detail}</span>{/if}
  </div>
{/snippet}
{#if metrics}
  <div class="workspace-settings">
    <span>Controller · {f?.controller_ready ? 'Ready' : 'Unavailable'}</span>
    <span>Release · {data?.framework || '—'}</span>
    {#if data && !data.fixtures}<button disabled={stale} onclick={manageSecrets}>
        Manage secrets
      </button>{/if}
  </div>
{/if}
<dl class="telemetry" hidden={!metrics}>
  {@render metric(
    'DB read',
    f?.observed ? utc(f.observed).slice(11) + ' UTC' : '—',
    utc(f?.observed),
  )}
  {@render metric(
    'Agent turns',
    fmt(f?.agents),
    f?.token_reservation == null
      ? 'No recorded reservation'
      : fmt(f.token_reservation) + ' tokens reserved',
  )}
  {@render metric(
    'Reserved trials',
    fmt(f?.reserved),
    f?.oldest_seconds == null
      ? 'No queue time recorded'
      : 'Oldest trial ' + fmt(f.oldest_seconds) + 's',
  )}
  {@render metric('Unresolved', fmt(f?.unresolved), 'Since migration', !!f?.unresolved)}
  {@render metric(
    'Runtime config',
    !data
      ? '—'
      : data.fixtures
        ? 'Staging · synthetic'
        : blocked
          ? 'Inference blocked'
          : 'Subscription',
    data?.fixtures
      ? 'Synthetic trials use one test unit each.'
      : blocked
        ? 'No provider calls.'
        : p?.action || 'Subscription runtime configured.',
    !!data && blocked && !data.fixtures,
  )}
  {@render metric(
    'Campaigns',
    data
      ? data.campaigns.filter((c) => c.desired === 'running').length +
          ' / ' +
          data.campaigns.length +
          ' running'
      : '—',
    'Active campaigns out of all campaigns.',
  )}
  {@render metric(
    'Last metered turn',
    utc(p?.verified),
    p?.verified ? utc(p.verified) + ' UTC' : '',
  )}
  {@render metric(
    'Latest observation',
    p?.state ? p.campaign + ' · ' + p.state : '—',
    p?.state ? [p.campaign, p.role, p.state, utc(p.updated) + ' UTC'].join(' · ') : '',
  )}
</dl>
{#if !stale && !data?.fixtures && p?.status && !['verified', 'unverified'].includes(p.status)}
  <div role="alert" class="warning">{p.action}</div>
{/if}
{#if !stale && (auth?.status || auth?.allowed || error)}
  <div class="warning" role="status">
    {auth?.status ? (messages[auth.status] ?? auth.status) : ''}
    {error}
    {#if auth?.allowed}<button disabled={pending} onclick={renew}>
        Refresh existing session
      </button>{/if}
  </div>
{/if}

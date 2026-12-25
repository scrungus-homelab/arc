<script lang="ts">
  import { onMount } from 'svelte'
  import { request } from './session'
  let status = $state('')
  let reason = $state('')
  let available = $state(false)
  let code = $state('')
  let url = $state('')
  let handle = $state('')
  let timer: ReturnType<typeof setTimeout>
  let busy = $state(false)
  let closed = false
  async function run(action: string) {
    if (busy || closed) return
    busy = true
    clearTimeout(timer)
    try {
      const response = await request(
        '/codex/' + action,
        action === 'status'
          ? {}
          : {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
              body: JSON.stringify(handle ? { handle } : {}),
            },
      )
      if (response.status === 404) return
      if (!response.ok) throw Error()
      const result = await response.json()
      if (closed) return
      available = result.available ?? available
      status = result.state ?? 'connecting'
      reason = result.reason ?? ''
      code = result.code ?? ''
      url = result.url ?? ''
      handle = result.handle ?? handle
      if (
        ['checking', 'disconnecting', 'cancelling'].includes(status) ||
        (status === 'connecting' && !handle)
      ) {
        handle = ''
        timer = setTimeout(() => run('status'), 2000)
      } else if (handle && ['connecting', 'pending'].includes(status)) {
        timer = setTimeout(() => run('progress'), 2000)
      } else {
        handle = ''
        if (action === 'progress') available = true
      }
    } catch {
      handle = code = url = ''
      status = 'error'
      reason = 'Check the profile before starting a new attempt.'
    } finally {
      busy = false
    }
  }
  onMount(() => {
    void run('status')
    return () => {
      closed = true
      clearTimeout(timer)
    }
  })
</script>

{#if status}
  <section aria-label="Codex connection" aria-live="polite">
    <strong>Codex · {status}</strong>
    {reason}
    {#if code}
      <span>Open the login page and enter this code.</span>
      <a href={url} target="_blank" rel="noreferrer">Open device login</a>
      <code>{code}</code>
    {/if}
    {#if status === 'error'}
      <button type="button" disabled={busy} onclick={() => run('status')}>Check status</button>
      <button type="button" disabled={!available || busy} onclick={() => run('disconnect')}>
        Clear incomplete login
      </button>
    {:else if status === 'connected'}
      <button type="button" disabled={busy} onclick={() => run('disconnect')}>
        Disconnect Codex
      </button>
    {:else if handle && (status === 'connecting' || status === 'pending')}
      <button type="button" disabled={busy} onclick={() => run('cancel')}>Cancel login</button>
    {:else if status === 'disconnected'}
      <button type="button" disabled={!available || busy} onclick={() => run('connect')}>
        Connect Codex
      </button>
    {/if}
  </section>
{/if}

<style>
  section {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  :global(#codex-slot) section {
    background: #191b1e;
    border: 1px solid #41464a;
    padding: 14px;
    margin: 14px 0;
  }
  code {
    font-size: 1.2rem;
    letter-spacing: 0.08em;
    user-select: all;
    color: #ffad80;
  }
</style>

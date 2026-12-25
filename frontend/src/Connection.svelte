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
  let copyNotice = $state('')
  let copyTimer: ReturnType<typeof setTimeout>
  let copyAttempt = 0

  async function copyCode(event: MouseEvent) {
    const button = event.currentTarget as HTMLButtonElement
    const value = code
    const attempt = ++copyAttempt
    clearTimeout(copyTimer)
    copyNotice = ''
    try {
      await navigator.clipboard.writeText(value)
      if (closed || attempt !== copyAttempt || code !== value) return
      copyNotice = 'Copied!'
    } catch {
      if (closed || attempt !== copyAttempt || code !== value) return
      const range = document.createRange()
      range.selectNodeContents(button.querySelector('code')!)
      const selection = window.getSelection()
      selection?.removeAllRanges()
      selection?.addRange(range)
      copyNotice = 'Clipboard blocked. Copy the code manually.'
    }
    copyTimer = setTimeout(() => (copyNotice = ''), 2500)
  }

  async function run(action: string) {
    if (busy || closed) return
    busy = true
    const signal = AbortSignal.timeout(12000)
    clearTimeout(timer)
    try {
      const response = await request(
        '/codex/' + action,
        action === 'status'
          ? { signal, cache: 'no-store' }
          : {
              signal,
              method: 'POST',
              headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
              body: JSON.stringify(handle ? { handle } : {}),
            },
      )
      if (response.status === 404 && !status) return
      if (response.status === 409 && action !== 'status') {
        handle = code = url = ''
        status = 'checking'
        reason = 'The previous login ended. Checking your Codex profile…'
        timer = setTimeout(() => run('status'), 250)
        return
      }
      if (!response.ok) throw Error()
      const result = await response.json()
      if (closed) return
      available = result.available ?? available
      status = result.state ?? 'connecting'
      reason =
        result.reason ?? (status === 'error' ? 'ARC could not verify your Codex profile.' : '')
      if (code !== result.code) copyNotice = ''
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
      if (closed) return
      if (action === 'progress' && handle) {
        reason = 'Connection interrupted. Retrying automatically…'
        timer = setTimeout(() => run('progress'), 2000)
        return
      }
      handle = code = url = ''
      available = false
      status = 'error'
      reason = 'Could not reach ARC. Check your connection and retry.'
    } finally {
      busy = false
    }
  }
  onMount(() => {
    void run('status')
    return () => {
      closed = true
      clearTimeout(copyTimer)
      clearTimeout(timer)
    }
  })
</script>

{#if status}
  <section aria-label="Codex connection" aria-live="polite">
    <strong data-state={status}>Codex · {status}</strong>
    {reason}
    {#if code}
      <span>Open the login page and enter this code.</span>
      <a href={url} target="_blank" rel="noreferrer">Open device login</a>
      <button
        type="button"
        class="copy-code"
        title="Copy device code"
        aria-label="Copy device code"
        onclick={copyCode}
      >
        <code>{code}</code>
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        >
          <rect x="8" y="8" width="13" height="13" rx="2" />
          <path d="M15 5V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h1" />
        </svg>
      </button>
      {#if copyNotice}<span role="status">{copyNotice}</span>{/if}
    {/if}
    {#if status === 'error'}
      <button type="button" disabled={busy} onclick={() => run(available ? 'probe' : 'status')}>
        Check status
      </button>
      {#if available}
        <button type="button" disabled={busy} onclick={() => run('disconnect')}>
          Sign out and reset Codex
        </button>
      {/if}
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
  strong {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    color: var(--dim);
  }
  strong::before {
    content: '';
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: currentColor;
  }
  strong[data-state='connected'] {
    color: #73e29e;
  }
  strong[data-state='connecting'] {
    color: var(--green);
  }
  strong[data-state='checking'] {
    color: #8ccaff;
  }
  strong[data-state='pending'] {
    color: #c9abff;
  }
  strong[data-state='disconnecting'] {
    color: var(--yellow);
  }
  strong[data-state='cancelling'] {
    color: #ffad80;
  }
  strong[data-state='error'] {
    color: var(--red);
  }
  @media (prefers-reduced-motion: no-preference) {
    strong:is(
        [data-state='connecting'],
        [data-state='checking'],
        [data-state='pending'],
        [data-state='disconnecting'],
        [data-state='cancelling']
      )::before {
      animation: pulse 1.5s ease-in-out infinite;
    }
  }
  @keyframes pulse {
    50% {
      opacity: 0.45;
    }
  }
  .copy-code {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    color: #ffad80;
    cursor: pointer;
  }
  code {
    font-size: 1.2rem;
    letter-spacing: 0.08em;
    user-select: all;
    color: #ffad80;
  }
</style>

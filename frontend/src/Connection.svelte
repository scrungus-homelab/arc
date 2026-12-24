<script lang="ts">
  import { onMount } from 'svelte'
  import { request } from './session'
  let status = $state('')
  let reason = $state('')
  let available = $state(false)
  let code = $state('')
  let url = $state('')
  let handle = ''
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
      if (handle && ['connecting', 'pending'].includes(status)) {
        timer = setTimeout(() => run('progress'), 2000)
      } else handle = ''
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
  <section aria-label="Codex connection">
    Codex · {status}
    {reason}
    {#if code}
      <a href={url} target="_blank" rel="noreferrer">Open device login</a>
      <code>{code}</code>
    {/if}
    {#if status === 'connected'}
      <button disabled={busy} onclick={() => run('disconnect')}>Disconnect Codex</button>
    {:else if status === 'connecting' || status === 'pending'}
      <button disabled={busy} onclick={() => run('cancel')}>Cancel login</button>
    {:else}
      <button disabled={!available || busy} onclick={() => run('connect')}>Connect Codex</button>
    {/if}
  </section>
{/if}

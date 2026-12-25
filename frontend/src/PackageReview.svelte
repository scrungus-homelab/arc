<script lang="ts">
  import { request as fetch } from './session'
  let { name, pin, repo, changed }: { name: string; pin: string; repo: string; changed: boolean } =
    $props()
  type Review = {
    main: string
    package: string
    relation: string
    paths: string[]
    total: number
    different: number
  }
  let result = $state<Review>()
  let error = $state('')
  let busy = $state(false)
  async function check() {
    busy = true
    result = undefined
    error = ''
    try {
      const response = await fetch('/package-review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
        body: JSON.stringify({ name }),
      })
      const data = await response.json()
      if (!response.ok) {
        error = data.error || 'Package comparison unavailable.'
        return
      }
      if (data.package !== pin || ((pin || data.main) && !/^[a-f0-9]{40}$/.test(data.main)))
        throw Error()
      result = data
    } catch {
      error = 'Package comparison unavailable. Refresh and retry.'
    } finally {
      busy = false
    }
  }
</script>

<div class="package-check">
  <button type="button" disabled={busy} onclick={check}>
    {busy ? 'Checking repository…' : pin ? 'Compare .arc with main' : 'Check main on GitHub'}
  </button>
  <div aria-live="polite">
    {#if error}
      <p class="warning">{error}</p>
    {:else if result && !pin}
      <p>
        {result.main
          ? 'GitHub connected · main ' + result.main.slice(0, 8)
          : 'GitHub connected · no main branch yet'}
      </p>
    {:else if result}
      <p>Registered {pin.slice(0, 8)} · main {result.main.slice(0, 8)}</p>
      {#if result.total}
        <p class="warning">
          Review {result.total} incoming .arc {result.total === 1 ? 'file' : 'files'} before adopting
          the upstream package.
        </p>
        <ul>
          {#each result.paths as path}<li>{path}</li>{/each}
        </ul>
        {#if result.total > result.paths.length}<p>
            Showing the first {result.paths.length} files.
          </p>{/if}
      {:else if result.relation === 'ahead'}
        <p>The registered revision is ahead of main. No incoming .arc changes.</p>
      {:else if result.different}
        <p>Only the registered branch changed .arc. No incoming package changes.</p>
      {:else}
        <p>The registered .arc files match main.</p>
      {/if}
      {#if repo && result.different}
        <a
          href={repo + 'compare/' + pin + '..' + result.main}
          target="_blank"
          rel="noopener noreferrer"
          referrerpolicy="no-referrer"
        >
          Compare revisions ↗
        </a>
      {/if}
    {:else if changed && !busy}
      <p>
        The last research sync found .arc changes since integration. Check the registered package
        separately.
      </p>
    {/if}
  </div>
</div>

<style>
  .package-check {
    margin-top: 0.65rem;
    overflow-wrap: anywhere;
  }
  ul {
    padding-left: 1.2rem;
    max-height: 10rem;
    overflow: auto;
  }
</style>

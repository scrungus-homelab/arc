<script lang="ts">
  import { onMount, type Snippet } from 'svelte'
  import { request } from './session'
  let {
    name,
    pin,
    repo,
    enabled,
    children,
  }: { name: string; pin: string; repo: string; enabled: boolean; children: Snippet } = $props()
  type Review = {
    main: string
    package: string
    paths: string[]
    total: number
  }
  let result = $state<Review>()
  let failed = $state(false)

  // The parent keys this component by campaign, repository and registered commit.
  onMount(() => {
    if (!enabled) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    let busy = false
    let due = 0
    async function check() {
      if (document.hidden || busy || Date.now() < due) return
      busy = true
      try {
        const response = await request('/package-review', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
          body: JSON.stringify({ name }),
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(30000)]),
        })
        if (!response.ok) throw Error()
        const data: Review = await response.json()
        if (
          data.package !== pin ||
          !/^[a-f0-9]{40}$/.test(data.main) ||
          !Array.isArray(data.paths) ||
          !Number.isSafeInteger(data.total)
        )
          throw Error()
        result = data
        failed = false
      } catch {
        result = undefined
        failed = true
      } finally {
        busy = false
        if (!controller.signal.aborted) {
          const delay = failed ? 60000 : 300000
          due = Date.now() + delay
          timer = setTimeout(check, delay)
        }
      }
    }
    // Skip transient selections while navigating the campaign list.
    timer = setTimeout(check, 350)
    document.addEventListener('visibilitychange', check)
    return () => {
      controller.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', check)
    }
  })
</script>

{#if result && result.total > 0}
  <section class="package-check" aria-label="Repository changes">
    <h3>Repository changes</h3>
    <p>{result.total} incoming .arc {result.total === 1 ? 'file' : 'files'} on main</p>
    <ul>
      {#each result.paths as path}<li>{path}</li>{/each}
    </ul>
    {#if result.total > result.paths.length}<p>
        Showing the first {result.paths.length} files.
      </p>{/if}
    <a
      href={repo + 'compare/' + pin + '...' + result.main}
      target="_blank"
      rel="noopener noreferrer"
      referrerpolicy="no-referrer"
    >
      Review changes ↗
    </a>
  </section>
{/if}

<details>
  <summary>Diagnostics</summary>
  {@render children()}
  {#if failed}
    <p>Repository check unavailable. ARC will retry automatically.</p>
  {:else if result}
    <p>Registered {pin.slice(0, 8)} · main {result.main.slice(0, 8)}</p>
  {/if}
</details>

<style>
  .package-check {
    padding: 12px;
    border: 1px solid #45494b;
    overflow-wrap: anywhere;
  }
  .package-check a {
    display: inline-block;
    padding: 7px 10px;
    border: 1px solid currentColor;
    text-decoration: none;
  }
  ul {
    padding-left: 1.2rem;
    max-height: 10rem;
    overflow: auto;
  }
</style>

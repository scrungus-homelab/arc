import { request } from './session'

const get = (id) => document.getElementById(id)
const panel = get('discovery')
const mode = get('historyMode')
const paths = get('historyPaths')
const commits = get('historyCount')
const preview = get('historyPreview')
const status = get('historyStatus')
const list = get('historyItems')
const approve = get('historyApprove')
let identity, review, pending

function clear() {
  pending?.abort()
  pending = null
  review = null
  approve.checked = false
  get('historyReview').hidden = true
  status.textContent = ''
  list.replaceChildren()
  preview.disabled = false
}

export function resetDiscovery() {
  clear()
  identity = null
  panel.hidden = true
  mode.value = 'empty'
  paths.value = ''
  commits.value = '20'
  get('historyScope').hidden = true
}

export function selectRepository(repo) {
  if (JSON.stringify(repo) === JSON.stringify(identity)) return
  resetDiscovery()
  if (!repo.repository) return
  mode.querySelector('[value=auto]').hidden = !repo.github_id
  mode.value = repo.github_id ? 'auto' : 'empty'
  get('history-auto').hidden = mode.value !== 'auto'
  identity = repo
  panel.hidden = false
}

function selection() {
  const scope = {
    commits: Number(commits.value),
    paths: paths.value
      .split('\n')
      .map((p) => p.trim())
      .filter(Boolean),
  }
  const form = get('controls').elements
  const data = { ...identity, name: form.name.value, mode: 'subscription', discovery: scope }
  if (!identity.github_id) data.package = form.package.value
  return data
}

export function attachDiscovery(body) {
  if (panel.hidden) return
  if (mode.value !== 'import') {
    if (identity?.github_id) body.auto_discovery = mode.value === 'auto'
    return
  }
  const data = selection()
  if (
    !review ||
    review.signature !== JSON.stringify(data) ||
    !approve.checked ||
    body.repository !== data.repository ||
    body.github_id !== data.github_id ||
    body.name !== data.name ||
    body.package !== data.package
  ) {
    throw Error('Preview and approve the current scope or choose to start without history.')
  }
  body.action = 'create-with-knowledge'
  body.discovery = data.discovery
  body.discovery_digest = review.digest
}

mode.onchange = () => {
  get('history-auto').hidden = mode.value !== 'auto'
  clear()
  get('historyScope').hidden = mode.value !== 'import'
}
commits.onchange = paths.oninput = clear
for (const field of ['name', 'package', 'repository'])
  get('controls').elements[field].addEventListener('input', clear)
preview.onclick = async () => {
  clear()
  const data = selection()
  const form = get('controls').elements
  for (const field of [form.name, form.package]) if (!field.reportValidity()) return
  if (!data.github_id && !data.package) {
    status.textContent = 'Enter the reviewed package commit first.'
    return
  }
  if (
    data.discovery.paths.length > 4 ||
    (!data.discovery.commits && !data.discovery.paths.length)
  ) {
    status.textContent = 'Choose at least one source and up to four documents.'
    return
  }
  const operation = (pending = new AbortController())
  preview.disabled = true
  status.textContent = 'Reading the selected history…'
  try {
    const headers = { 'Content-Type': 'application/json', 'X-ARC-Control': '1' }
    if (data.github_id) {
      headers['X-ARC-Project'] = data.repository
      headers['X-ARC-Repository-ID'] = data.github_id
    }
    const r = await request('/api', {
      method: 'POST',
      headers,
      signal: operation.signal,
      body: JSON.stringify({
        ...data,
        action: 'preview-knowledge',
        request: crypto.randomUUID(),
      }),
    })
    const result = await r.json()
    if (pending !== operation) return
    if (!r.ok) throw Error(result.error || 'Preview unavailable. Check the selected paths.')
    const total = result.items.reduce((n, item) => n + item.claim.length, 0)
    const pin = result.items[0].origin.head || result.items[0].origin.commit
    status.textContent =
      result.items.length +
      ' unverified leads · ' +
      pin.slice(0, 12) +
      ' · ' +
      result.truncated +
      ' shortened · ' +
      result.skipped +
      ' empty. Reading the excerpts once would take roughly ' +
      Math.ceil(total / 4).toLocaleString() +
      ' input tokens at four characters per token. Analist instructions, reasoning and output are extra.'
    for (const item of result.items) {
      const entry = document.createElement('article')
      const title = document.createElement('strong')
      title.textContent =
        item.subject + (item.origin.path ? ' · character ' + item.origin.offset : '')
      const text = document.createElement('p')
      text.textContent = item.claim
      entry.append(title, text)
      list.append(entry)
    }
    review = { signature: JSON.stringify(data), digest: result.digest }
    get('historyReview').hidden = false
  } catch (e) {
    if (pending === operation) status.textContent = e.message
  } finally {
    if (pending === operation) {
      pending = null
      preview.disabled = false
    }
  }
}

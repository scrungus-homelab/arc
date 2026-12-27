import { request as fetch } from './session'
// Values exist only in this independent dialog, never in a campaign draft.
const byId = (id) => document.getElementById(id)
const manager = byId('secrets')
const field = byId('agent-environment')
const list = byId('secret-list')
const key = byId('secret-name')
const value = byId('secret-value')
const status = byId('secret-status')
let campaign,
  revision = 0,
  replacing,
  busy = false
async function api(action, params = {}) {
  const response = await fetch('/agent-secrets', {
    method: 'POST',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
    body: JSON.stringify({ action, ...params }),
  })
  const data = await response.json()
  if (!response.ok || !Array.isArray(data.secrets))
    throw Error(data.error || 'Secrets unavailable.')
  return data
}
function reset() {
  key.value = value.value = ''
  replacing = null
  key.disabled = false
  byId('secret-save').textContent = 'Save secret'
  byId('secret-reset').hidden = true
}
function render(rows) {
  list.replaceChildren()
  if (!rows.length) list.textContent = 'No secrets saved yet.'
  for (const { name, id, version, campaigns } of rows) {
    const row = document.createElement('div')
    const label = document.createElement('strong')
    label.textContent = name
    const usage = document.createElement('small')
    usage.textContent = campaigns.length
      ? 'Remove from these campaigns to edit · ' + campaigns.join(', ')
      : 'Unused'
    row.append(label, usage)
    for (const action of ['Replace', 'Delete']) {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = action
      button.disabled = !!campaigns.length
      button.onclick = () => {
        if (action === 'Delete') {
          if (confirm('Delete ' + name + '?')) mutate('delete', { id, version })
          return
        }
        reset()
        replacing = { id, version }
        key.value = name
        key.disabled = true
        byId('secret-save').textContent = 'Replace value'
        byId('secret-reset').hidden = false
        value.focus()
      }
      row.append(button)
    }
    list.append(row)
  }
}
async function mutate(action, params) {
  if (busy) return
  busy = true
  status.textContent = 'Working…'
  byId('secret-fields').disabled = true
  try {
    const { secrets: rows } = await api(action, params)
    if (!manager.open) return
    reset()
    render(rows)
    status.textContent =
      action === 'list'
        ? ''
        : action === 'delete'
          ? 'Deleted.'
          : 'Saved. Select the key in a campaign to share it.'
  } catch (e) {
    status.textContent = e.message
  } finally {
    busy = false
    byId('secret-fields').disabled = false
  }
}
export function manageSecrets() {
  if (busy) return
  reset()
  list.replaceChildren()
  manager.showModal()
  mutate('list')
}
byId('secret-form').onsubmit = (event) => {
  event.preventDefault()
  const params = { ...(replacing || { name: key.value.trim() }), value: value.value }
  value.value = ''
  mutate(replacing ? 'replace' : 'create', params)
}
byId('secret-reset').onclick = reset
byId('secret-close').onclick = () => manager.close()
manager.oncancel = (event) => {
  if (busy) event.preventDefault()
}
manager.onclick = (event) => {
  if (!busy && event.target === manager && !manager.matches(':hover')) manager.close()
}
manager.onclose = () => {
  reset()
  if (!field.hidden && byId('editor').open) load(campaign, true)
}
byId('manage-secrets').onclick = manageSecrets
function describePermissions() {
  const summary = byId('permission-summary')
  const names = [...byId('env-options').querySelectorAll('input:checked')].map(
    (input) => input.parentElement.textContent,
  )
  const hosts = byId('env-hosts').value.trim()
  summary.hidden = field.hidden || (!names.length && !hosts)
  const target = campaign || byId('controls').elements.repository.value
  summary.textContent =
    'Agent access for ' +
    target +
    ' · ' +
    [names.join(', '), hosts || 'Public HTTPS blocked'].filter(Boolean).join(' · ')
}
field.addEventListener('input', describePermissions)
export function environment(enabled, name) {
  byId('permission-summary').hidden = true
  revision++
  field.hidden = !enabled
  field.open = false
  byId('env-hosts').value = ''
  byId('env-hosts').disabled = true
  campaign = name
  const options = byId('env-options')
  delete options.dataset.ready
  options.replaceChildren()
  field.ontoggle = () => {
    if (field.open && enabled && !options.dataset.ready) load(name, false)
  }
}
async function load(name, preserve) {
  const id = ++revision
  const box = byId('env-options')
  const choices = new Map([...box.querySelectorAll('input')].map((el) => [el.value, el.checked]))
  delete box.dataset.ready
  box.dataset.ready = 'loading'
  box.textContent = 'Loading…'
  try {
    const { secrets: rows, hosts } = await api('list')
    if (id !== revision) return
    box.textContent = rows.length ? '' : 'No secrets saved yet.'
    for (const row of rows) {
      const input = document.createElement('input')
      input.type = 'checkbox'
      input.value = JSON.stringify({ id: row.id, version: row.version })
      input.checked =
        preserve && choices.has(input.value)
          ? choices.get(input.value)
          : row.campaigns.includes(name)
      const label = document.createElement('label')
      label.append(input, document.createTextNode(row.name))
      box.append(label)
    }
    if (!preserve) byId('env-hosts').value = (hosts?.[name] || []).join(', ')
    byId('env-hosts').disabled = false
    box.dataset.ready = 'yes'
    describePermissions()
  } catch {
    if (id !== revision) return
    delete box.dataset.ready
    byId('permission-summary').hidden = true
    byId('env-hosts').disabled = true
    box.textContent = 'Secrets unavailable. Existing grants will stay unchanged.'
  }
}
export function attachEnvironment(body) {
  const box = byId('env-options')
  if (!field.hidden && box.dataset.ready === 'loading')
    throw Error('Wait for agent permissions to load before saving.')
  if (field.hidden || !['configure', 'create'].includes(body.action) || box.dataset.ready !== 'yes')
    return
  body.hosts = byId('env-hosts')
    .value.toLowerCase()
    .split(/[,\s]+/)
    .filter(Boolean)
  body.environment = [...box.querySelectorAll('input:checked')].map((el) => JSON.parse(el.value))
}

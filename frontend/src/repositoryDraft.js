// In-memory drafts live only for this authenticated page. Never cache permissions.
import { agentSettings, restoreModels } from './agentModels'
import { owner } from './session'
import { environment } from './environment'
import { selectRepository } from './discovery'
const saved = new Map()
const get = (id) => document.getElementById(id)
const fields = ['name', 'package', 'objective', 'model', 'concurrency', 'budget']
export function checkRules() {
  return Array.from(get('check-list').children, (row) => ({
    path: row.querySelector('input').value.trim(),
    test: row.querySelector('select').value,
    value: row.querySelector('textarea').value,
  }))
}

export function identity(repository, githubId, enrollment) {
  return repository
    ? JSON.stringify([
        owner,
        repository.toLowerCase(),
        githubId ? ['github', githubId] : ['enrolled', enrollment],
      ])
    : ''
}

export function remember(request) {
  if (!request?.identity) return
  const form = get('controls')
  saved.set(request.identity, {
    values: Object.fromEntries(fields.map((k) => [k, form.elements[k].value])),
    models: agentSettings(),
    history: ['historyMode', 'historyCount', 'historyPaths'].map((id) => [id, get(id).value]),
    draft: request.draft,
    checks: checkRules(),
    signature: request.signature,
    id: request.id,
  })
}

export function forget(request) {
  if (request?.identity) saved.delete(request.identity)
}

export function switchDraft(request, key, repository, githubId, name, addCheck) {
  if (request.identity === key) return
  const form = get('controls')
  const restore = saved.get(key)
  const first = !request.identity && !request.selectedBefore
  remember(request)
  request.identity = key
  if (key) request.selectedBefore = true
  request.githubId = githubId
  request.draft = restore?.draft
  request.signature = restore?.signature
  request.id = restore?.id
  form.elements.repository.value = repository
  form.elements.package.disabled = !!githubId
  form.elements.package.parentElement.hidden = !!githubId
  form.elements.name.readOnly = !githubId
  form.elements.name.value = name
  if (!first || restore) {
    const defaults = {
      name,
      package: '',
      objective: '',
      model: 'subscription-default',
      concurrency: 'auto',
      budget: '0',
    }
    for (const k of fields) {
      const value = restore?.values[k] ?? defaults[k]
      const target = form.elements[k]
      if (k !== 'model') target.value = value
    }
    restoreModels({ ...restore?.values, ...restore?.models })
  }
  get('check-list').replaceChildren()
  get('editable-paths').value = ''
  get('checks').hidden = !githubId
  restore?.checks.forEach(addCheck)
  environment(!!key)
  selectRepository({ repository, github_id: githubId })
  if (restore) {
    for (const [id, value] of restore.history) get(id).value = value
    get('historyMode').onchange()
  }
  get('error').textContent = restore
    ? 'Draft restored. Review history and permissions before creating.'
    : ''
}

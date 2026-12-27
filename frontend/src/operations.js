import { startModels, updateModels, attachModels } from './agentModels'
import { resourceLimits } from './resourceLimits'
import { environment, attachEnvironment } from './environment.js'
import { chat } from './chat'
import { identity, remember, forget, switchDraft, checkRules } from './repositoryDraft'
import { resetDiscovery, attachDiscovery } from './discovery'
import { productPanel } from './products'
import { knowledgePanel } from './knowledge'
import { githubApp, owner, request as fetch } from './session'
import { effectiveLimit } from './metrics'
import './operations.css'

// The dashboard owns polling. Dialog requests keep the reviewed revision and
// operation identity across refreshes and ambiguous network failures.
let refresh, selectCampaign, askAbout
export function initialize(callback, select, ask) {
  askAbout = ask
  selectCampaign = select
  refresh = callback
}
export function setOverview(data) {
  overview = data
  const open = data?.campaigns.find((c) => c.name === research?.campaign)
  if (open && research && research.briefing !== JSON.stringify(open.briefing)) renderFindings(open)
  if (data && owner && !dialog.open) {
    try {
      const saved = sessionStorage.getItem('arc.pendingBudget')
      if (saved) {
        sessionStorage.removeItem('arc.pendingBudget')
        const draft = JSON.parse(saved)
        const campaign = data.campaigns.find((c) => c.name === draft.campaign)
        if (
          draft.owner === owner &&
          draft.until > Date.now() &&
          campaign &&
          campaign.desired !== 'stopped' &&
          /^\d+$/.test(draft.amount)
        ) {
          edit('budget', campaign)
          form.elements.budget.value = draft.amount
          byId('context').textContent += ' · Draft restored. Review before saving.'
        }
      }
    } catch {
      /* Storage can be unavailable. */
    }
  }
  if (dialog.open && request?.action === 'create' && data) repositoryOptions()
}

const byId = (id) => document.getElementById(id)
const form = byId('controls'),
  dialog = byId('editor')
const titles = {
  create: 'New campaign',
  configure: 'Configure',
  discover: 'Discover repository',
  budget: 'Change budget',
  approve: 'Approve and start',
  pause: 'Pause',
  resume: 'Resume',
  stop: 'Stop permanently',
}
const fmt = (n) => n.toLocaleString()
let request, overview
function add(parent, tag, text, cls) {
  const el = document.createElement(tag)
  if (text !== undefined) el.textContent = text
  if (cls) el.className = cls
  parent.appendChild(el)
  return el
}
let modelLoad
async function modelOptions(mode, current) {
  modelLoad?.abort()
  modelLoad = null
  startModels(mode, current)
  const status = byId('model-status')
  status.textContent = ''
  if (mode === 'fixture') return
  status.textContent = 'Loading Codex models…'
  const load = (modelLoad = new AbortController())
  const { signal } = load
  const timer = setTimeout(() => load.abort(), 60000)
  try {
    if (overview.fixtures || overview.subscription !== 'configured') throw Error()
    while (!signal.aborted) {
      const response = await fetch('/models', {
        method: 'POST',
        signal,
        body: '{}',
        headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
      })
      if (!response.ok) throw Error()
      const data = await response.json()
      const { models } = data
      if (signal.aborted) return
      if (models === null) {
        await new Promise((resolve) => setTimeout(resolve, 1500))
        continue
      }
      if (!models.length) throw Error()
      updateModels(data)
      status.textContent = ''
      return
    }
  } catch {
    // The subscription runtime may be busy.
  } finally {
    clearTimeout(timer)
  }
  if (modelLoad === load)
    status.textContent =
      overview?.subscription === 'blocked'
        ? 'Connect Codex to see available models and reasoning levels.'
        : 'Codex catalogue unavailable. Saved selections remain available.'
}
dialog.addEventListener('close', () => modelLoad?.abort())
form.elements.mode.onchange = () => modelOptions(form.elements.mode.value)
let inventory,
  projectTimer,
  refreshUntil = 0
let inventoryUnavailable = false
let connected = [],
  projectIds = {}
async function refreshProjects(fresh = true) {
  if (!githubApp || !dialog.open || request?.action !== 'create') return
  if (inventory && (!fresh || inventory.fresh)) return
  inventory?.abort()
  const load = (inventory = new AbortController())
  load.fresh = fresh
  try {
    const response = await fetch('/_arc/github/status', {
      signal: load.signal,
      cache: 'no-store',
      headers: fresh ? { 'X-ARC-Refresh': '1' } : {},
    })
    if (!response.ok) throw Error()
    const { state, login, projects, ids } = await response.json()
    if (load !== inventory || !dialog.open || request?.action !== 'create') return
    const messages = {
      unmapped:
        'No GitHub username is recorded in Accounts. You can still use enrolled repositories.',
      missing:
        'Choose repositories on GitHub to grant ARC access. This list refreshes automatically.',
      restricted: 'Check whether the GitHub App installation is suspended.',
      unavailable: 'GitHub is unavailable. ARC will retry automatically.',
    }
    if (state === 'unavailable') throw Error()
    inventoryUnavailable = false
    const link = byId('repo-connect')
    link.hidden = state === 'unmapped'
    projectIds = ids ?? {}
    connected = messages[state]
      ? []
      : projects.filter((repo) => /^[1-9][0-9]*$/.test(projectIds[repo]))
    byId('repo-status').textContent =
      messages[state] ?? '@' + login + ' · ' + projects.length + ' connected'
  } catch {
    if (load !== inventory) return
    inventoryUnavailable = true
    byId('repo-status').textContent = 'Repository list unavailable. ARC will retry automatically.'
  } finally {
    if (inventory === load) inventory = null
  }
  if (overview) repositoryOptions()
}
dialog.addEventListener('close', () => {
  remember(request)
  inventoryUnavailable = false
  resetDiscovery()
  const connection = byId('codex-connection')
  if (connection) byId('codex-home').append(connection)
  inventory?.abort()
  inventory = null
  connected = []
  projectIds = {}
  refreshUntil = 0
  clearInterval(projectTimer)
  byId('repo-status').textContent = ''
})
function returnedToCampaign() {
  if (!document.hidden && dialog.open && request?.action === 'create') {
    refreshUntil = Date.now() + 20000
    refreshProjects()
  }
}
window.addEventListener('focus', returnedToCampaign)
window.addEventListener('pageshow', returnedToCampaign)
document.addEventListener('visibilitychange', returnedToCampaign)
byId('repo-connect').addEventListener('click', () => {
  refreshUntil = Date.now() + 60000
})

function repositoryOptions() {
  // Keep the submitted selection fixed until the controller answers.
  if (form.inert) return
  const panel = byId('repo-setup')
  panel.hidden = overview.fixtures || !Array.isArray(overview.repositories)
  if (panel.hidden) return
  const connect = byId('repo-connect')
  const slug = githubApp || overview.githubApp
  if (connect.dataset.slug !== (slug || '')) {
    connect.dataset.slug = slug || ''
    connect.hidden = !/^[a-z0-9][a-z0-9-]{0,99}$/.test(slug ?? '')
    if (!connect.hidden) {
      connect.textContent = 'Choose repositories on GitHub ↗'
      connect.href = 'https://github.com/apps/' + slug + '/installations/new'
    }
  }
  const picker = byId('repo-picker')
  const bindings = overview.repositories
  const known = new Set(
    [...bindings, ...overview.campaigns.filter((c) => !c.github_project)].map((b) =>
      b.repository?.toLowerCase(),
    ),
  )
  const personal = connected.filter((repo) => !known.has(repo.toLowerCase()))
  const choice = form.elements.repository.value.toLowerCase()
  const signature = JSON.stringify([
    bindings,
    personal,
    projectIds,
    connect.hidden,
    inventoryUnavailable,
  ])
  if (!picker.disabled && picker.dataset.bindings === signature) return
  picker.dataset.bindings = signature
  const options = bindings.map(({ name, repository }) => new Option(repository, name))
  for (const repo of personal) options.push(new Option(repo, repo))
  picker.replaceChildren(
    new Option(options.length ? 'Choose a repository' : 'No available repositories', ''),
    ...options,
  )
  const previous =
    bindings.find((b) => b.repository.toLowerCase() === choice)?.name ??
    personal.find((repo) => repo.toLowerCase() === choice)
  const enrollment = bindings.find((b) => b.name === previous)
  const matches =
    previous &&
    request.identity ===
      identity(choice, enrollment ? undefined : projectIds[previous], enrollment?.name)
  picker.value = matches
    ? previous
    : !request.selectedBefore && !choice && !bindings.length && personal.length === 1
      ? personal[0]
      : ''
  picker.required = true
  picker.disabled = false
  form.elements.repository.parentElement.hidden = true
  const availability = () => {
    const unavailable = inventoryUnavailable && request.githubId
    picker.setCustomValidity(unavailable ? 'Waiting to verify repository access.' : '')
    byId('chat-launch').disabled = !request.identity || !!unavailable
    byId('discard-draft').hidden = !request.identity
    byId('cancel').textContent = request.identity ? 'Save draft & close' : 'Cancel'
  }
  picker.onchange = () => {
    const selected = bindings.find((b) => b.name === picker.value)
    const project = personal.find((repo) => repo === picker.value)
    const repository = selected?.repository ?? project ?? ''
    const githubId = project ? projectIds[project] : undefined
    const key = identity(repository, githubId, selected?.name)
    if (request.identity === key) {
      availability()
      return
    }
    let slug = project
      ?.split('/')[1]
      .toLowerCase()
      .replace(/[^a-z0-9-]+/g, '-')
      .replace(/^(?![a-z])/, 'project-')
      .slice(0, 63)
    if (slug) {
      const names = new Set(overview.campaigns.map((c) => c.name))
      const base = slug
      for (let n = 2; names.has(slug); n++) {
        const suffix = '-' + n
        slug = base.slice(0, 63 - suffix.length) + suffix
      }
    }
    if (draft.open) dismiss()
    switchDraft(request, key, repository, githubId, selected?.name ?? slug ?? '', addCheck)
    availability()
    byId('repo-help').textContent = project
      ? 'Accepted changes go to arc/research.'
      : selected
        ? 'Ready for campaign setup.'
        : connect.hidden
          ? 'Choose an available repository.'
          : 'Choose all repositories or specific ones on GitHub. This list updates automatically.'
  }
  if (matches) availability()
  else {
    picker.onchange()
    if (choice)
      byId('error').textContent =
        'Repository access changed. Choose a verified repository to continue.'
  }
}

const draft = byId('draft-chat')
let closeDraft
function dismiss() {
  closeDraft?.()
  closeDraft = null
  draft.close()
}
draft.oncancel = dismiss
byId('chat-launch').onclick = () => {
  const repository = form.elements.repository.value
  if (!repository) {
    byId('error').textContent = 'Select a repository first.'
    return
  }
  byId('error').textContent = ''
  const draftId = request.draft || crypto.randomUUID()
  draft.showModal()
  closeDraft = chat(
    draft,
    {
      repository,
      draft: draftId,
      name: form.elements.name.value,
      github_id: request.githubId,
    },
    {
      form,
      hasChecks: () => byId('check-list').childElementCount > 0,
      ready: () => (request.draft = draftId),
      close: dismiss,
      applyChecks: (rules) => {
        if (showChecks(rules)) {
          dismiss()
          byId('check-list').querySelector('input')?.focus()
        }
      },
    },
  )
}
function showChecks(rules) {
  const list = byId('check-list')
  if (
    list.childElementCount &&
    !confirm('Replace the checks currently in this form with the reviewed draft?')
  )
    return false
  list.replaceChildren()
  byId('checks').hidden = false
  rules.forEach(addCheck)
  return true
}
function addCheck(rule = {}) {
  const list = byId('check-list')
  const row = add(list, 'div', '', 'check-row')
  const path = add(add(row, 'label', 'File path'), 'input')
  path.required = true
  path.placeholder = 'result.json'
  path.value = rule.path || ''
  const test = add(add(row, 'label', 'Check'), 'select')
  for (const [value, label] of [
    ['contains', 'Contains'],
    ['excludes', 'Does not contain'],
    ['equals', 'Matches exactly'],
    ['json-equals', 'Matches JSON'],
  ])
    test.add(new Option(label, value))
  test.value = rule.test || 'contains'
  const value = add(add(row, 'label', 'Expected text or JSON'), 'textarea')
  value.required = true
  value.value = rule.value || ''
  const remove = add(row, 'button', 'Remove check')
  remove.type = 'button'
  remove.onclick = () => row.remove()
}
byId('add-check').onclick = () => addCheck()
export function edit(action, c = {}) {
  if (byId('confirm').disabled) return
  byId('check-list').replaceChildren()
  byId('editable-paths').value = (c.config?.paths || []).filter((p) => p !== '**').join('\n')
  byId('restricted-workspace').hidden = !byId('editable-paths').value
  byId('automatic-workspace').hidden = !byId('restricted-workspace').hidden
  byId('checks').hidden = action !== 'configure' || !c.checks_editable
  if (!byId('checks').hidden) (c.config.checks || []).forEach(addCheck)
  byId('chat-launch').disabled = false
  byId('chat-launch').hidden = action !== 'create' || overview.fixtures
  resetDiscovery()
  environment(!overview.fixtures && action === 'configure', c.name)
  byId('repo-setup').hidden = true
  byId('repo-picker').disabled = true
  byId('repo-picker').setCustomValidity('')
  byId('repo-picker').value = ''
  form.elements.name.readOnly = false
  const fields = {
    create: ['name', 'repository', 'mode', 'package', 'objective', 'model', 'budget'],
    configure: ['objective', 'model', 'budget'],
    budget: ['budget'],
  }
  if (!overview.fixtures) {
    fields.create.push('concurrency')
    fields.configure.push('concurrency')
  }
  const applyResources = resourceLimits(action === 'configure' ? c : null)
  form.dataset.budgetCampaign = action === 'budget' ? c.name : ''
  request = {
    action,
    name: c.name,
    revision: c.revision,
    applyResources,
    originalLimit: effectiveLimit(c),
  }
  byId('discard-draft').hidden = true
  byId('cancel').textContent = 'Cancel'
  const title =
    action === 'approve'
      ? 'Start'
      : action === 'pause' && c.activity === 'queued'
        ? 'Cancel start'
        : titles[action]
  byId('confirm').textContent = action === 'configure' ? 'Save changes' : title
  byId('confirm').classList.toggle('destructive', action === 'stop')
  byId('heading').textContent = title
  byId('context').textContent = c.name
    ? [
        c.name,
        c.repository,
        c.mode,
        c.package,
        c.config.objective,
        c.config.model,
        fmt(effectiveLimit(c)) + ' current limit',
      ]
        .filter(Boolean)
        .join(' · ')
    : 'New campaigns start paused.'
  if (action === 'configure') byId('context').textContent = c.name + ' · ' + c.repository
  if (action === 'create' && !overview.fixtures)
    byId('context').textContent = 'New campaigns start paused. Select a repository to begin.'
  if (action === 'discover')
    byId('context').textContent =
      'Index this pinned repository and recent commits as unverified leads. This uses no model tokens and leaves the campaign paused.'
  byId('error').textContent = ''
  const values = {
    concurrency: 'auto',
    model: overview.fixtures ? 'fixture' : 'subscription-default',
    mode: overview.fixtures ? 'fixture' : 'subscription',
    budget: effectiveLimit(c) ?? 0,
    ...c.config,
  }
  for (const el of form.querySelectorAll('[name]')) {
    el.disabled = !(fields[action] || []).includes(el.name)
    el.parentElement.hidden = el.disabled
    el.value = values[el.name] ?? ''
  }
  const review = byId('mission-review')
  review.hidden = action !== 'configure' || !c.agenda?.legacy
  if (!review.hidden) {
    const project = c.repository.split('/').pop().replace(/[-_]+/g, ' ')
    const task = values.objective.trim()
    const text = `Improve the reliability and performance of ${project} over time. Preserve existing behaviour and verify each improvement against a baseline.`
    const example = ` Initial focus — ${task}`
    const suggestion = text.length + example.length <= 2000 ? text + example : text
    byId('mission-draft').textContent = suggestion
    byId('use-mission').onclick = () => {
      const field = form.elements.objective
      if (
        field.value !== values.objective &&
        field.value !== suggestion &&
        !confirm('Replace your unsaved mission?\n\n' + field.value + '\n\nWith\n\n' + suggestion)
      )
        return
      field.value = suggestion
      field.dispatchEvent(new Event('input', { bubbles: true }))
      field.focus()
    }
  }
  if (action === 'create') {
    if (!overview.fixtures) form.elements.mode.parentElement.hidden = true
    if (!form.elements.model.disabled) modelOptions(values.mode)
    repositoryOptions()
    if (!byId('repo-setup').hidden)
      byId('context').textContent = 'Drafts stay in this tab. Campaigns start paused.'
  }
  const advanced = byId('advanced')
  advanced.hidden = form.elements.concurrency.disabled && form.elements.model.disabled
  advanced.open = action === 'configure' || overview.fixtures
  form.elements.mode.querySelector('[value=fixture]').disabled = !overview.fixtures
  if (action !== 'create' && !form.elements.model.disabled) modelOptions(c.mode || values.mode, c)
  const connection = byId('codex-connection')
  if (connection && action === 'create' && !overview.fixtures) byId('codex-slot').append(connection)
  if (overview && c.mode === 'subscription' && ['approve', 'resume', 'pause'].includes(action)) {
    form.requestSubmit()
    return
  }
  dialog.showModal()
  if (action === 'create' && githubApp) {
    refreshProjects()
    projectTimer = setInterval(() => {
      if (!connected.length || !document.hidden)
        refreshProjects(!connected.length || Date.now() < refreshUntil)
    }, 4000)
  }
}

// Backdrop events target the dialog itself, as do clicks on its padding.
function onBackdrop(event) {
  if (event.target !== dialog) return false
  const box = dialog.getBoundingClientRect()
  return (
    event.clientX < box.left ||
    event.clientX >= box.right ||
    event.clientY < box.top ||
    event.clientY >= box.bottom
  )
}
let backdropPress = false
dialog.addEventListener('pointerdown', (event) => {
  backdropPress = event.button === 0 && onBackdrop(event)
})
dialog.addEventListener('click', (event) => {
  if (backdropPress && onBackdrop(event) && !byId('cancel').disabled) dialog.close()
  backdropPress = false
})
dialog.oncancel = (event) => {
  if (byId('confirm').disabled) event.preventDefault()
}
byId('cancel').onclick = () => dialog.close()
byId('discard-draft').onclick = () => {
  if (!confirm('Discard this form draft? Submitted chat messages and usage are kept.')) return
  forget(request)
  request.identity = ''
  dialog.close()
}
form.onsubmit = async (event) => {
  event.preventDefault()
  if (byId('confirm').disabled) return
  if (!overview) {
    byId('error').textContent = 'Controller unavailable. Wait for fresh data before confirming.'
    return
  }
  const body = {
    action: request.action,
    name: request.name,
    revision: request.revision,
    ...Object.fromEntries(new FormData(form)),
  }
  try {
    attachModels(body)
    attachEnvironment(body)
  } catch (e) {
    byId('error').textContent = e.message
    return
  }
  if ('concurrency' in body && body.concurrency !== 'auto')
    body.concurrency = Number(body.concurrency)
  for (const k of ['budget']) if (k in body) body[k] = Number(body[k])
  const old = overview.campaigns.find((c) => c.name === body.name)
  if (body.action === 'configure') {
    if (body.budget !== request.originalLimit) body.new_budget = body.budget
    delete body.budget
  }
  if (!byId('checks').hidden) {
    const rules = checkRules()
    body.checks = rules.length ? rules : null
    const paths = byId('editable-paths')
      .value.split('\n')
      .map((p) => p.trim())
      .filter(Boolean)
    if (paths.length || old?.config.paths) body.paths = paths.length ? paths : ['**']
  }
  if (request.applyResources && !request.applyResources(body)) return
  const headers = { 'Content-Type': 'application/json', 'X-ARC-Control': '1' }
  if (body.action === 'create' && !byId('repo-picker').disabled && form.elements.package.disabled) {
    if (
      inventoryUnavailable ||
      !request.githubId ||
      request.githubId !== projectIds[body.repository] ||
      request.identity !== identity(body.repository, request.githubId)
    ) {
      byId('error').textContent = 'Verify the selected repository before creating.'
      return
    }
    body.github_id = request.githubId
    headers['X-ARC-Project'] = body.repository
    headers['X-ARC-Repository-ID'] = body.github_id
  }
  if (body.action === 'create') {
    try {
      if (request.draft) body.draft = request.draft
      attachDiscovery(body)
    } catch (e) {
      byId('error').textContent = e.message
      return
    }
  }
  const signature = JSON.stringify(body)
  if (request.signature !== signature) {
    request.signature = signature
    request.id = crypto.randomUUID()
  }
  body.request = request.id
  const confirm = byId('confirm')
  const title = confirm.textContent
  form.inert = true
  confirm.textContent = 'Saving…'
  byId('discard-draft').disabled = confirm.disabled = byId('cancel').disabled = true
  try {
    const r = await fetch('/api', {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
    })
    if (!r.ok) throw Error((await r.json()).error || 'Request denied')
    forget(request)
    request.identity = ''
    dialog.close()
    await refresh()
    if (request.action === 'create' && overview?.campaigns.some((c) => c.name === body.name))
      selectCampaign(body.name)
  } catch (e) {
    if (!dialog.open) dialog.showModal()
    byId('error').textContent = e.message
  } finally {
    form.inert = false
    confirm.textContent = title
    byId('discard-draft').disabled = confirm.disabled = byId('cancel').disabled = false
    if (dialog.open && overview && request.action === 'create') repositoryOptions()
  }
}

// Research reads are explicit snapshots. Ignore late responses after navigation.
const actions = {
  guidance: 'Give guidance',
  hypothesis: 'Add hypothesis',
  investigation: 'Queue investigation',
  prioritize: 'Set priority',
  pause: 'Pause direction',
  resume: 'Resume direction',
}
const proposal = byId('proposal'),
  lookup = byId('lookup')
const show = (id, value) => {
  byId(id).textContent = value
}
const describe = (value) =>
  typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value)
const key = (id) => String(id)
let research, pending
function notice(message, failed = false) {
  show('notice', message)
  byId('notice').classList.toggle('failed', failed)
}
function options(id, values, label) {
  const select = byId(id)
  select.replaceChildren(new Option(label, ''))
  for (const value of [...new Set(values.filter(Boolean))].sort())
    select.add(new Option(value, value))
}
const tabs = ['findings', 'investigations', 'products', 'activity']
function showTab(tab, navigate = true) {
  if (!tabs.includes(tab)) tab = 'findings'
  if (tab === 'products') research.products.open()
  else research.products.close()
  for (const button of byId('research-views').children) {
    button.setAttribute('aria-pressed', String(tab === button.dataset.tab))
    byId(button.dataset.tab).hidden = tab !== button.dataset.tab
  }
  if (navigate) {
    const url = new URL(location.href)
    url.searchParams.delete('record')
    url.searchParams.set('tab', tab)
    history.replaceState(history.state, '', url)
  }
}
for (const button of byId('research-views').children)
  button.onclick = () => showTab(button.dataset.tab)
function renderFindings(c) {
  research.briefing = JSON.stringify(c.briefing)
  const panel = byId('outcomes')
  panel.replaceChildren()
  const data = c.briefing || {}
  const results = data.results || []
  const seen = new Set()
  for (const item of [
    data.latest_decision,
    data.latest_review,
    data.mastermind,
    data.analist,
    ...results,
  ]) {
    if (!item || seen.has(item.id)) continue
    seen.add(item.id)
    const record = add(panel, 'article')
    add(record, 'small', item.author + ' · ' + new Date(item.created).toLocaleString())
    add(
      record,
      'h2',
      item === data.latest_decision
        ? 'Latest decision'
        : item === data.latest_review
          ? 'Latest review'
          : item.kind === 'conclusion'
            ? 'Why the Mastermind recommended stopping'
            : item.title,
    )
    if (item.body) add(record, 'p', item.body)
    if (item.details?.next_step) add(record, 'p', item.details.next_step)
    if (item.details?.concern) add(record, 'p', item.details.concern, 'warning')
    add(record, 'button', 'Inspect evidence ↗').onclick = () => inspect(item.id)
  }
  if (!seen.size) {
    add(panel, 'h2', c.discovery_status === 'complete' ? 'Repository indexed' : 'No findings yet')
    add(
      panel,
      'p',
      c.discovery_status === 'complete'
        ? 'Discovery located sources for the agents to review. No research results have been recorded yet.'
        : 'Findings and independent evaluations will appear here as research progresses.',
    )
  }
  const count = c.discovery?.leads
  if (count && !c.discovery.commissioned && !data.analist)
    add(
      panel,
      'p',
      'Repository review has not been queued yet. The Analist can review sources during approved research.',
    )
  show(
    'source-state',
    count
      ? fmt(count) +
          ' leads indexed during discovery. Commit subjects and file paths are unverified sources.'
      : 'Inspect claims, review history and supporting records.',
  )
}
function renderReviewQueue(items) {
  const box = byId('review-queue')
  box.hidden = !items.length
  const rows = box.querySelector('div')
  rows.replaceChildren()
  if (items.length)
    add(rows, 'p', 'Oldest unreviewed results. Assessment is separate from claim validation.')
  for (const r of items) add(rows, 'button', r.title + ' · #' + r.id).onclick = () => inspect(r.id)
}
export function restoreResearch(data) {
  const params = new URL(location.href).searchParams
  const view = params.get('view')
  const c = data.campaigns.find((row) => row.name === params.get('campaign'))
  if (research) closeWorkspace()
  if (c && view === 'research')
    openResearch(c, { tab: params.get('tab'), record: params.get('record') }, false)
}

export function mountCampaignChat(root, c, close, resize, selected, clearSelection) {
  const current = () => overview?.campaigns.find((row) => row.name === c.name)
  return chat(
    root,
    { campaign: c.name },
    {
      close,
      resize,
      selected,
      clearSelection,
      inspect: (record) => openResearch(current() || c, { record }),
      guide:
        c.desired === 'stopped'
          ? null
          : (text, action = 'guidance') => contribute(current() || c, action, text),
      applyObjective:
        c.desired === 'paused'
          ? (text) => {
              const row = current()
              if (row?.desired !== 'paused') return
              edit('configure', row)
              form.elements.objective.value = text
              form.elements.objective.focus()
            }
          : null,
      applyChecks:
        c.desired === 'paused' && c.checks_editable
          ? (rules) => {
              const row = current()
              if (row?.desired !== 'paused' || !row.checks_editable) return
              edit('configure', row)
              showChecks(rules)
            }
          : null,
    },
  )
}

export function openResearch(c, { tab, record } = {}, navigate = true) {
  if (navigate) {
    const url = new URL(location.href)
    url.searchParams.set('campaign', c.name)
    url.searchParams.set('view', 'research')
    url.searchParams.delete('record')
    url.searchParams.delete('tab')
    if (record) url.searchParams.set('record', record)
    if (tab) url.searchParams.set('tab', tab)
    history.pushState({ research: true }, '', url)
  }
  research?.products.close()
  research = { campaign: c.name, q: '', cursors: [''], nodes: [], frontier: [], read: 0 }
  research.products = productPanel(c.name, inspect)
  research.knowledge = knowledgePanel(c.name, inspect)
  research.initialRecord = record
  showTab(record ? 'activity' : tab || 'findings', false)
  renderFindings(c)
  byId('contribute').hidden = c.desired === 'stopped'
  byId('overview').hidden = true
  byId('research').hidden = false
  byId('back').focus()
  show('campaign', c.name)
  show('objective', c.config.objective || 'Mission pending review')
  const imported = byId('imported')
  imported.replaceChildren()
  imported.hidden = !c.history_counts
  if (c.history_counts) {
    add(imported, 'summary', 'Imported history by category')
    add(
      imported,
      'p',
      'These counts describe the original import. Search Activity for subsequent work.',
    )
    for (const [kind, count] of Object.entries(c.history_counts))
      add(imported, 'div', kind + ' · ' + fmt(count))
    if (c.source_digest) add(imported, 'small', 'Import fingerprint · ' + c.source_digest)
  }
  for (const id of [
    'timeline',
    'record',
    'abstract',
    'usage',
    'history',
    'atlas',
    'loaded',
    'frontier',
    'pages',
  ])
    show(id, '')
  byId('digest').hidden = true
  byId('digest').open = false
  byId('map').open = false
  byId('growth').open = false
  byId('review-queue').hidden = true
  byId('more').hidden = true
  lookup.reset()
  options('phase', [], 'All states')
  options('kind', [], 'All kinds on page')
  renderTimeline()
  window.scrollTo(0, 0)
  loadResearch()
}
byId('back').onclick = () => {
  if (history.state?.research) return history.back()
  const url = new URL(location.href)
  url.searchParams.delete('view')
  url.searchParams.delete('tab')
  url.searchParams.delete('record')
  history.replaceState(null, '', url)
  closeWorkspace()
}
function closeWorkspace() {
  research.products.close()
  research.knowledge.close()
  research = null
  byId('research').hidden = true
  byId('overview').hidden = false
  document.querySelector('[data-research]')?.focus({ preventScroll: true })
  window.scrollTo(0, 0)
}
async function loadResearch(q = '', cursors = [''], node = null, message = '', back = false) {
  const state = research,
    read = ++state.read
  const params = new URLSearchParams({ campaign: state.campaign, activity: '1' })
  if (node != null) params.set('node', node)
  if (q) params.set('q', q)
  if (cursors.at(-1) !== '') params.set('before', cursors.at(-1))
  notice(message + 'Loading research…')
  try {
    const response = await fetch('/research?' + params)
    if (!response.ok) throw Error('Research unavailable (' + response.status + ').')
    const data = await response.json()
    if (research !== state || state.read !== read) return
    if (node != null) {
      showTab('activity', false)
      if (!data.nodes.some((n) => key(n.id) === key(node))) throw Error('Record unavailable.')
      if (back) state.trail.pop()
      else if (state.selected != null && key(node) !== key(state.selected)) {
        state.trail.push(state.selected)
      }
      renderRecord(node, data, cursors)
      byId('record').focus()
    } else {
      Object.assign(state, {
        q,
        cursors,
        nodes: data.nodes,
        edges: data.edges,
        next: data.next,
        frontier: data.frontier,
        offset: data.frontier_next,
        loading: false,
        snapshot: read,
      })
      lookup.elements.q.value = q
      if (data.objective) show('objective', data.objective)
      show('abstract', describe(data.summary || ''))
      byId('digest').hidden = !data.summary
      renderReviewQueue(data.awaiting_assessment || [])
      try {
        renderHistory(data.usage || {}, data.growth || [], data.week || [], data.profiles || [])
      } catch {
        show('history', 'Usage details unavailable. Refresh to retry.')
      }
      options(
        'phase',
        data.frontier.map((n) => n.status),
        'All states',
      )
      options(
        'kind',
        data.nodes.map((n) => n.kind),
        'All kinds on page',
      )
      renderFrontier()
      renderTimeline()
      if (state.initialRecord) {
        const id = state.initialRecord
        state.initialRecord = null
        return inspect(id)
      }
    }
    notice(message + 'Snapshot at ' + new Date().toLocaleTimeString())
  } catch (error) {
    if (research === state && read === state.read)
      notice(message + error.message + ' Displayed data may be stale.', true)
  }
}
lookup.onsubmit = (e) => {
  e.preventDefault()
  loadResearch(lookup.elements.q.value.trim())
}
byId('clear').onclick = () => loadResearch()
byId('reload').onclick = () => {
  research.knowledge.refresh()
  loadResearch(research.q)
}
byId('older').onclick = () => loadResearch(research.q, [...research.cursors, research.next])
byId('newer').onclick = () => loadResearch(research.q, research.cursors.slice(0, -1))
byId('phase').onchange = () => renderFrontier()
byId('kind').onchange = () => {
  research.read++
  notice('')
  renderTimeline()
}

function pager(parent, items, start, size, render) {
  if (items.length <= size) return
  const bar = add(parent, 'div', undefined, 'pager')
  const prev = add(bar, 'button', 'Previous')
  prev.disabled = start === 0
  prev.onclick = () => render(start - size)
  add(bar, 'small', start + 1 + '–' + Math.min(items.length, start + size) + ' of ' + items.length)
  const next = add(bar, 'button', 'Next')
  next.disabled = start + size >= items.length
  next.onclick = () => render(start + size)
}
function renderFrontier(start = 0) {
  const phase = byId('phase').value
  const items = research.frontier.filter((n) => !phase || n.status === phase)
  show('frontier', items.length ? '' : 'No investigations here.')
  research.start = start
  show('pages', '')
  byId('more').hidden = research.offset == null
  byId('more').disabled = !!research.loading
  show('loaded', research.frontier.length + ' loaded · ' + items.length + ' matching')
  pager(byId('pages'), items, start, 6, renderFrontier)
  for (const item of items.slice(start, start + 6)) {
    const card = add(byId('frontier'), 'article')
    add(card, 'small', item.status + ' · Priority ' + (item.priority ?? 'unset'))
    add(card, 'b', item.title)
    if (item.goal_title) add(card, 'small', 'Goal · ' + item.goal_title)
    if (item.author)
      add(
        card,
        'small',
        'Proposed by ' + item.author + (item.assignment ? ' · ' + item.assignment : ''),
      )
    if (item.body && item.body !== item.reason) add(card, 'p', item.body)
    if (item.outcome)
      add(card, 'button', item.outcome.title + ' ↗').onclick = () => inspect(item.outcome.id)
    if (item.cancellation)
      add(
        card,
        'small',
        (item.status === 'active' ? 'Draining · ' : 'Cancelled · ') + item.cancellation,
      )
    if (item.blocked_by?.length)
      add(card, 'small', 'Waiting for ' + item.blocked_by.map((id) => '#' + id).join(', '))
    if (item.awaiting_grade) add(card, 'small', 'Awaiting evaluation')
    if (item.reason) {
      const why = add(card, 'details')
      add(why, 'summary', 'Priority rationale')
      add(why, 'p', item.reason)
    }
    const nav = add(card, 'nav')
    add(nav, 'button', 'Inspect').onclick = () => inspect(item.id)
    if (['queued', 'paused'].includes(item.status)) {
      for (const action of ['prioritize', item.status === 'paused' ? 'resume' : 'pause'])
        add(nav, 'button', actions[action]).onclick = () => propose(action, item)
    }
  }
}
function renderTimeline() {
  research.trail = []
  research.selected = null
  const kind = byId('kind').value
  const nodes = research.nodes.filter((n) => !kind || n.kind === kind)
  show('timeline', nodes.length ? '' : 'No records on this page.')
  byId('timeline').scrollTop = 0
  byId('newer').disabled = research.cursors.length === 1
  byId('older').disabled = research.next == null || research.next === ''
  show('page', 'Page ' + research.cursors.length)
  for (const n of nodes) {
    const button = add(byId('timeline'), 'button')
    button.dataset.node = n.id
    add(
      button,
      'small',
      [n.kind, n.status, n.created && new Date(n.created).toLocaleDateString()]
        .filter(Boolean)
        .join(' · '),
    )
    add(button, 'span', n.title)
    button.title = n.title
    button.onclick = () => inspect(n.id)
  }
  if (nodes.length) renderRecord(nodes[0].id, research, [''], nodes)
  else {
    show('record', 'Try another search or clear the filters.')
    show('atlas', 'No records on this page.')
  }
}
function inspect(id) {
  showTab('activity', false)
  loadResearch('', [''], id)
}
function renderRecord(id, data, cursors = [''], visibleNodes = data.nodes) {
  const nodes = new Map(data.nodes.map((n) => [key(n.id), n]))
  const current = key(id),
    n = nodes.get(current),
    panel = byId('record')
  for (const button of byId('timeline').children)
    button.setAttribute('aria-current', String(button.dataset.node === current))
  research.selected = id
  renderMap(visibleNodes, data.edges, id)
  panel.replaceChildren()
  if (research.trail.length) {
    add(panel, 'button', '← Previous record').onclick = () =>
      loadResearch('', [''], research.trail.at(-1), '', true)
  }
  add(
    panel,
    'small',
    [n.kind, n.status, n.created && new Date(n.created).toLocaleString()]
      .filter(Boolean)
      .join(' · '),
  )
  add(panel, 'h2', n.title)
  const campaign = overview?.campaigns.find((c) => c.name === research.campaign)
  if (campaign?.mode === 'subscription')
    add(panel, 'button', 'Ask about this record').onclick = () => {
      closeWorkspace()
      askAbout(campaign.name, Number(id))
    }
  add(
    panel,
    'small',
    ['#' + id, n.author, 'Confidence · ' + (n.confidence ?? 'Unspecified')]
      .filter(Boolean)
      .join(' · '),
  )
  if (n.operation) add(panel, 'small', 'Operation · ' + n.operation)
  for (const turn of n.invocations || []) invocation(panel, turn)
  if (n.kind === 'evaluation') compareMeasurements(panel, n)
  else if (n.body) add(panel, 'div', n.body, 'prose')
  add(panel, 'h3', 'Evidence')
  const refs = Array.isArray(n.evidence) ? n.evidence : n.evidence ? [n.evidence] : []
  if (!refs.length)
    add(
      panel,
      'small',
      n.kind === 'acceptance'
        ? 'Follow the evaluation link below for the independent measurement.'
        : 'No direct attachment. Check related records for provenance.',
    )
  for (const ref of refs) {
    const digest = typeof ref === 'string' ? ref : ref?.digest
    if (
      ['evaluation', 'implementation', 'citation'].includes(n.kind) &&
      typeof digest === 'string' &&
      /^[a-f0-9]{64}$/.test(digest)
    ) {
      const link = add(panel, 'a', 'Open original artifact ↗')
      link.href = '/research?' + new URLSearchParams({ campaign: research.campaign, artifact: id })
      link.target = '_blank'
      link.rel = 'noopener'
      const download = add(panel, 'a', 'Download JSON')
      download.href = link.href
      download.download = digest + '.json'
    }
    add(panel, 'pre', describe(ref), 'prose')
  }
  if (n.trial_evidence?.length) {
    const group = add(panel, 'nav')
    group.setAttribute('aria-label', 'Evidence from the same trial')
    for (const ref of n.trial_evidence)
      add(group, 'button', 'View ' + ref.kind + ' #' + ref.id).onclick = () => inspect(ref.id)
  }
  if (n.metadata && Object.keys(n.metadata).length) {
    const details = add(panel, 'details')
    add(details, 'summary', 'Metadata & artifacts')
    details.ontoggle = () => {
      if (details.open && details.children.length === 1)
        add(details, 'pre', describe(n.metadata), 'prose')
    }
  }
  const edges = data.edges.filter((e) => key(e.source) === current || key(e.target) === current)
  add(panel, 'h3', 'Relationships on this page · ' + edges.length)
  if (data === research) {
    add(panel, 'button', 'Explore neighborhood').onclick = () => inspect(id)
  } else if (data.next != null || cursors.length > 1) {
    const navigation = add(panel, 'nav')
    if (cursors.length > 1)
      add(navigation, 'button', 'Newer connections').onclick = () =>
        loadResearch('', cursors.slice(0, -1), id)
    if (data.next != null)
      add(navigation, 'button', 'Older connections').onclick = () =>
        loadResearch('', [...cursors, data.next], id)
  }
  if (!edges.length) {
    if (data !== research) add(panel, 'small', 'No connected records returned.')
    return
  }
  const graph = add(panel, 'div')
  function drawEdges(start = 0) {
    graph.replaceChildren()
    const net = add(graph, 'div', undefined, 'network')
    const incoming = add(net, 'div')
    add(net, 'div', n.title, 'hub')
    const outgoing = add(net, 'div')
    for (const edge of edges.slice(start, start + 10)) {
      const out = key(edge.source) === current
      const other = out ? edge.target : edge.source
      const title = nodes.get(key(other))?.title || 'Record ' + other
      const button = add(out ? outgoing : incoming, 'button', undefined, 'neighbor')
      button.classList.toggle('conflict', /contradict|reject|supersed/i.test(edge.relation))
      add(button, 'b', (out ? 'To · ' : 'From · ') + edge.relation)
      add(button, 'span', title)
      button.title = out
        ? n.title + ' → ' + edge.relation + ' → ' + title
        : title + ' → ' + edge.relation + ' → ' + n.title
      button.onclick = () => inspect(other)
    }
    pager(graph, edges, start, 10, drawEdges)
  }
  drawEdges()
}

export function contribute(c, action, text = '') {
  if (c.desired === 'stopped') return
  propose(action, null, c.name)
  if (text.trim()) {
    proposal.elements.title.value =
      action === 'guidance' ? 'Research direction' : text.trim().slice(0, 100)
    proposal.elements.body.value = text
    proposal.elements.body.focus()
  }
}
byId('contribute').onclick = () => propose('investigation')
function propose(action, item, campaign = research.campaign) {
  pending = {
    campaign,
    action,
    node: item?.id ?? null,
    revision: item?.revision,
  }
  proposal.reset()
  show('intent', actions[action])
  show('target', [campaign, item?.title].filter(Boolean).join(' · '))
  show('denied', '')
  const { title, priority } = proposal.elements
  title.parentElement.hidden = !!item
  title.disabled = !!item
  priority.disabled = !['prioritize', 'investigation'].includes(action)
  priority.parentElement.hidden = priority.disabled
  priority.value = item?.priority ?? 0
  proposal.elements.body.disabled = !!item
  proposal.elements.body.parentElement.hidden = !!item
  byId('input').showModal()
}
byId('dismiss').onclick = () => byId('input').close()
byId('input').oncancel = (e) => {
  if (byId('submit').disabled) e.preventDefault()
}
proposal.onsubmit = async (event) => {
  event.preventDefault()
  if (byId('submit').disabled) return
  const fields = proposal.elements
  const payload = {
    campaign: pending.campaign,
    action: pending.action,
    node: pending.node,
    revision: pending.revision,
    title: fields.title.value.trim(),
    body: fields.body.disabled ? undefined : fields.body.value.trim(),
    priority: fields.priority.valueAsNumber,
  }
  if (!fields.title.disabled && (!payload.title || !payload.body)) {
    show('denied', 'Complete all visible fields.')
    return
  }
  // Reuse the same operation identity on an ambiguous network failure.
  const signature = JSON.stringify(payload)
  if (signature !== pending.signature) {
    pending.signature = signature
    pending.request = crypto.randomUUID()
  }
  payload.request = pending.request
  byId('submit').disabled = byId('dismiss').disabled = true
  show('denied', '')
  try {
    const response = await fetch('/research', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
      body: JSON.stringify(payload),
    })
    if (!response.ok) throw Error((await response.json()).error || 'Request denied')
    byId('input').close()
    if (research?.campaign === pending.campaign) loadResearch('', [''], null, 'Saved. ')
    else {
      const output = byId('saved-direction')
      output.textContent = actions[pending.action] + ' · Saved to ' + pending.campaign
      clearTimeout(output.timer)
      output.timer = setTimeout(() => (output.textContent = ''), 5000)
    }
    await refresh()
  } catch (error) {
    show('denied', error.message)
  } finally {
    byId('submit').disabled = byId('dismiss').disabled = false
  }
}

byId('more').onclick = async () => {
  const state = research,
    { snapshot, offset, campaign } = state
  if (state.loading || offset == null) return
  state.loading = true
  byId('more').disabled = true
  const active = () => state === research && snapshot === state.snapshot
  try {
    const r = await fetch('/research?' + new URLSearchParams({ campaign, frontier_offset: offset }))
    if (!r.ok) throw Error()
    const data = await r.json()
    if (!active()) return
    const phase = byId('phase').value
    const matching = () => state.frontier.filter((n) => !phase || phase === n.status).length
    const before = matching()
    // Priority may change between requests. Keep each investigation selectable once.
    const items = new Map(state.frontier.map((n) => [key(n.id), n]))
    for (const n of data.frontier) items.set(key(n.id), n)
    state.frontier = [...items.values()]
    state.offset = data.frontier_next
    options('phase', [phase, ...state.frontier.map((n) => n.status)], 'All states')
    byId('phase').value = phase
    const count = matching()
    const start =
      count > before
        ? Math.floor(before / 6) * 6
        : Math.min(state.start, Math.floor(Math.max(0, count - 1) / 6) * 6)
    renderFrontier(start)
    if (count > before) byId('frontier').children[before - start].querySelector('button').focus()
  } catch {
    if (active()) show('loaded', 'Could not load more investigations. Try again.')
  } finally {
    if (active()) state.loading = byId('more').disabled = false
  }
}

const cpu = (n) => duration(n == null ? null : n / 1e6)
function duration(ms) {
  if (!Number.isFinite(ms)) return 'Unknown'
  if (ms < 1 && ms > 0) return fmt(ms * 1000) + ' µs'
  if (ms < 1000) return fmt(ms) + ' ms'
  if (ms < 60000) return fmt(ms / 1000) + ' s'
  return Math.floor(ms / 60000) + ' min ' + fmt((ms % 60000) / 1000) + ' s'
}
function compareMeasurements(panel, n) {
  let evidence
  try {
    evidence = JSON.parse(n.body)
  } catch {
    add(panel, 'pre', n.body, 'prose')
    return
  }
  const batches = evidence?.profile === 'batched-measurement' && Array.isArray(evidence.batches)
  const reports = batches
    ? evidence.batches.flatMap((b) =>
        Array.isArray(b?.evidence?.measurements)
          ? b.evidence.measurements.map((m) => ({ ...m, profile: 'GPU batch ' + b.part }))
          : [],
      )
    : Array.isArray(evidence?.measurements)
      ? evidence.measurements
      : [evidence]
  const rows = []
  function pairs(a, b, path, seed, label, depth = 0) {
    if (depth > 8 || rows.length >= 1000) return
    if (Number.isFinite(a) && Number.isFinite(b)) {
      rows.push([label, seed ?? 'Unspecified', path || 'Value', a, b, b - a])
      return
    }
    if (!a || !b || typeof a !== 'object' || typeof b !== 'object') return
    if (Array.isArray(a) && Array.isArray(b)) {
      const id = (v) => v?.seed ?? v?.config?.seed
      const keyed = new Map(b.map((v) => [id(v), v]))
      if (keyed.size !== b.length || new Set(a.map(id)).size !== a.length) return
      for (const v of a)
        if (id(v) != null && keyed.has(id(v)))
          pairs(v, keyed.get(id(v)), path, id(v), label, depth + 1)
      return
    }
    for (const k of Object.keys(a))
      if (!['config', 'seed'].includes(k) && Object.hasOwn(b, k))
        pairs(a[k], b[k], path ? path + '.' + k : k, seed, label, depth + 1)
  }
  reports.forEach((r, i) => {
    if (!r || typeof r !== 'object') return
    const label = [i + 1, r.profile ?? evidence.profile ?? 'Unspecified', r.evaluator]
      .filter(Boolean)
      .join(' · ')
    pairs(r.baseline ?? r.incumbent ?? r.before, r.candidate ?? r.after, '', r.seed, label)
  })
  add(
    panel,
    'small',
    n.metadata?.stale
      ? 'Stale evaluation'
      : n.status === 'measured'
        ? 'Measurement only'
        : 'Research evaluation',
  )
  if (rows.length) {
    add(panel, 'h3', 'Paired measurements')
    const table = add(panel, 'div', '', 'scroll')
    table.tabIndex = 0
    table.setAttribute('role', 'region')
    table.setAttribute('aria-label', 'Paired measurements')
    const page = (start) => {
      table.replaceChildren()
      const grid = add(table, 'table')
      const head = add(add(grid, 'thead'), 'tr')
      for (const name of ['Run', 'Seed', 'Metric', 'Baseline', 'Candidate', 'Change'])
        add(head, 'th', name).scope = 'col'
      const body = add(grid, 'tbody')
      for (const values of rows.slice(start, start + 10)) {
        const row = add(body, 'tr')
        for (const value of values) add(row, 'td', String(value))
      }
      pager(table, rows, start, 10, page)
    }
    page(0)
    if (rows.length >= 1000)
      add(panel, 'small', 'Showing up to 1,000 pairs. See the artifact for all measurements.')
  }
  const raw = add(panel, 'details')
  add(raw, 'summary', 'Recorded evidence')
  raw.ontoggle = () => {
    if (raw.open && raw.children.length === 1) add(raw, 'pre', describe(evidence), 'prose')
  }
}
function performanceLabel(row) {
  if (row.kind === 'acceptance') return row.body?.slice(0, 12)
  if (row.kind !== 'evaluation') return ''
  try {
    const metrics = JSON.parse(row.body)
    const baseline = metrics.incumbent ?? metrics.baseline
    if (Number.isFinite(baseline) && Number.isFinite(metrics.candidate))
      return 'Reference ' + fmt(baseline) + ' → candidate ' + fmt(metrics.candidate)
    return Object.entries(metrics)
      .filter(([, v]) => Number.isFinite(v))
      .slice(0, 2)
      .map(([k, v]) => k + ' ' + fmt(v))
      .join(' · ')
  } catch {
    return ''
  }
}
function modelAnalytics(root, profiles) {
  if (!profiles.length) return
  const panel = add(root, 'details', undefined, 'modelAnalytics')
  add(
    panel,
    'summary',
    'Model analytics · ' + fmt(profiles.reduce((s, r) => s + r.attempts, 0)) + ' settled attempts',
  )
  add(
    panel,
    'small',
    'Requested settings · campaign lifetime. Worker attempts are grouped by investigation. Mixed settings stay separate. Each mastermind decision stands alone.',
  )
  const wrap = add(panel, 'div', undefined, 'scroll')
  wrap.tabIndex = 0
  const table = add(wrap, 'table')
  add(table, 'caption', 'Cost across attempts, including failures')
  const head = add(add(table, 'thead'), 'tr')
  add(head, 'th', 'Requested profile')
  for (const r of profiles) {
    const title = add(head, 'th', r.role + ' · ' + (r.effort ?? '—'))
    add(title, 'small', r.model ?? 'unknown')
  }
  const body = add(table, 'tbody')
  const ratio = (n, d) => (d && n != null ? fmt(Math.round((n / d) * 100) / 100) : '—')
  function metric(label, read, workerOnly = false) {
    const row = add(body, 'tr')
    add(row, 'th', label).scope = 'row'
    for (const r of profiles) add(row, 'td', workerOnly && r.role !== 'worker' ? '—' : read(r))
  }
  metric('Tasks', (r) => fmt(r.tasks))
  metric('Attempts', (r) => fmt(r.attempts))
  metric('Finished / failed / unknown', (r) => [r.finished, r.failed, r.unresolved].join(' / '))
  metric('Attempts per task', (r) => ratio(r.attempts, r.tasks))
  metric('Tokens', (r) => (r.tokens == null ? '—' : fmt(r.tokens) + (r.missing ? '*' : '')))
  metric('Tokens per task', (r) => ratio(r.missing ? null : r.tokens, r.tasks))
  metric('Passed / evaluated', (r) => r.passed + ' / ' + r.evaluated, true)
  metric('Tokens per pass', (r) => ratio(r.missing ? null : r.tokens, r.passed), true)
  metric('With planning per pass', (r) => ratio(r.combined_tokens, r.passed), true)
  metric('Weekly Δ (pp)', (r) => r.points ?? '—')
  metric('Quota samples', (r) => r.samples + ' / ' + r.attempts)
  metric('Observed reconnects', (r) => r.reconnects ?? '—')
  add(
    panel,
    'small',
    'Tokens per pass divides all worker tokens, including retries and ungraded work, by investigations with an independent pass. With planning adds the mastermind costs of those same attempts. * Partial usage disables cost ratios. Task difficulty and evaluation coverage vary.',
  )
  add(
    panel,
    'small',
    'Weekly Δ sums observed changes in shared account usage in percentage points. Rounded samples can include other clients. Zero movement does not imply free inference.',
  )
}

function invocation(panel, turn) {
  const t = turn.telemetry || {}
  const box = add(panel, 'div', undefined, 'invocation')
  add(
    box,
    'b',
    turn.role +
      ' · ' +
      turn.state +
      ' · ' +
      (turn.requested_model ?? 'unknown') +
      ' / ' +
      (turn.effort ?? '—'),
  )
  add(
    box,
    'small',
    'Reported model · ' +
      (t.reported_model ?? 'unavailable') +
      ' · ' +
      new Date(turn.updated).toLocaleString(),
  )
  const stats = []
  for (const [k, label] of [
    ['input_tokens', 'in'],
    ['cached_input_tokens', 'cached'],
    ['output_tokens', 'out'],
    ['reasoning_output_tokens', 'reasoning'],
  ])
    if (turn[k] != null) stats.push(fmt(turn[k]) + ' ' + label)
  if (turn.tokens == null) stats.push('No metered receipt')
  if (turn.wall_ms != null) stats.push(duration(turn.wall_ms) + ' wall')
  if (turn.cpu_ns != null) stats.push(cpu(turn.cpu_ns) + ' CPU')
  if (t.reconnects != null) stats.push(t.reconnects + ' reconnects')
  if (t.error_events != null) stats.push(t.error_events + ' error events')
  if (turn.provider_status) stats.push(turn.provider_status)
  add(box, 'small', stats.join(' · '))
  const pct = (w) => (w == null ? '—' : w.used + '%')
  add(
    box,
    'small',
    'Shared weekly usage · ' +
      pct(t.weekly_before) +
      ' → ' +
      pct(t.weekly_after) +
      (t.weekly_points == null ? ' · Δ unavailable' : ' · +' + t.weekly_points + ' pp'),
  )
  if (turn.investigation)
    add(box, 'button', 'Investigation #' + turn.investigation).onclick = () =>
      inspect(turn.investigation)
}

function renderHistory(usage, rows, week, profiles) {
  const units = usage.synthetic === true ? 'test units' : 'tokens'
  const total = (n) => (Number.isFinite(n) ? fmt(n) : 'Unknown')

  show('usage', '')
  function tile(label, value, detail) {
    const el = add(byId('usage'), 'div')
    add(el, 'small', label)
    add(el, 'b', value)
    if (detail) add(el, 'small', detail)
  }
  tile(
    usage.synthetic === true ? 'Synthetic · test units' : 'Tokens',
    total(usage.tokens) + ' / ' + total(effectiveLimit(usage)),
  )
  tile('CPU time', cpu(usage.cpu_ns), total(usage.cpu_samples) + ' samples')
  tile('Wall time', duration(usage.wall_ms))
  const missing = Object.entries(usage)
    .filter(([, value]) => value !== 0)
    .filter(([k]) => /missing|unknown/.test(k))
  if (missing.length)
    tile(
      'Missing data',
      missing.map(([k, v]) => k.replaceAll('_', ' ') + ' ' + total(v)).join(' · '),
    )
  const root = byId('history')
  root.replaceChildren()
  if (!usage.synthetic) modelAnalytics(root, profiles)
  if (week?.length && usage.synthetic !== true) {
    const panel = add(root, 'details')
    const sum = (key) => week.reduce((n, r) => n + r[key], 0)
    add(
      panel,
      'summary',
      '7 days · ' +
        total(sum('tokens')) +
        ' metered tokens · ' +
        total(sum('evaluations')) +
        ' evaluations · ' +
        total(sum('accepted')) +
        ' accepted',
    )
    add(
      panel,
      'small',
      'Controller records only. Today is partial. Imported charges are included in the lifetime total above.',
    )
    const wrapper = add(panel, 'div', undefined, 'scroll')
    wrapper.tabIndex = 0
    const table = add(wrapper, 'table')
    add(table, 'caption', 'Daily research activity in UTC')
    const header = add(add(table, 'thead'), 'tr')
    for (const label of [
      'Date',
      'Metered tokens',
      'Receipts',
      'Unknown charges',
      'Evaluations',
      'Accepted',
    ])
      add(header, 'th', label).scope = 'col'
    const body = add(table, 'tbody')
    const max = Math.max(1, ...week.map((r) => r.tokens))
    for (const d of week) {
      const row = add(body, 'tr')
      add(row, 'th', d.day).scope = 'row'
      const cell = add(row, 'td', total(d.tokens))
      const bar = add(cell, 'meter')
      bar.max = max
      bar.value = d.tokens
      bar.setAttribute('aria-hidden', 'true')
      for (const key of ['receipts', 'unresolved', 'evaluations', 'accepted'])
        add(row, 'td', total(d[key]))
    }
  }
  if (!rows.length) {
    add(root, 'small', 'No progress history available.')
    return
  }
  const counts = (kind) => rows.filter((r) => r.kind === kind).length
  add(
    root,
    'small',
    'Latest ' +
      rows.length +
      ' events · ' +
      counts('evaluation') +
      ' evaluations · ' +
      counts('acceptance') +
      ' accepted ' +
      (counts('acceptance') === 1 ? 'revision' : 'revisions'),
  )
  const runs = rows.filter((r) => r.kind !== 'acceptance')
  const agents = runs.filter((r) => r.kind === 'report' || r.kind === 'decision')
  if (runs.length)
    add(
      root,
      'small',
      'Missing in this history · ' +
        runs.filter((r) => r.metadata?.cpu_ns == null).length +
        ' CPU times · ' +
        runs.filter((r) => r.metadata?.wall_ms == null).length +
        ' wall times · ' +
        agents.filter((r) => r.metadata?.tokens == null).length +
        ' missing ' +
        units +
        ' records',
    )
  const filter = add(root, 'select')
  filter.setAttribute('aria-label', 'History events')
  filter.add(new Option('All events', ''))
  filter.add(new Option('Performance & acceptance', 'performance'))
  filter.add(new Option('Reports & decisions', 'agents'))
  const list = add(root, 'div')
  function page(start = 0) {
    list.replaceChildren()
    const items = rows.filter(
      (r) =>
        !filter.value ||
        (filter.value === 'performance') === ['evaluation', 'acceptance'].includes(r.kind),
    )
    if (!items.length) add(list, 'small', 'No matching events.')
    for (const r of items.slice(start, start + 5)) {
      const m = r.metadata || {},
        button = add(list, 'button', undefined, 'event')
      const when = add(button, 'span')
      add(when, 'b', r.kind)
      add(
        when,
        'small',
        new Date(r.created).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' }),
      )
      const info = add(button, 'span')
      add(info, 'b', r.title)
      add(info, 'small', [m.verdict || r.status, performanceLabel(r)].filter(Boolean).join(' · '))
      const cost = []
      if (m.tokens != null) cost.push(fmt(m.tokens) + ' ' + units)
      if (m.cpu_ns != null) cost.push(cpu(m.cpu_ns) + ' CPU')
      if (m.wall_ms != null) cost.push(duration(m.wall_ms) + ' wall')
      add(button, 'small', cost.join(' · ') || (r.kind === 'acceptance' ? '' : 'Usage unavailable'))
      button.onclick = () => inspect(r.id)
    }
    pager(list, items, start, 5, page)
  }
  filter.onchange = () => page()
  page()
}

// Keep labels at a readable physical size even in narrow viewports.
function svg(parent, tag, attrs = {}, text) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, value)
  if (text != null) el.textContent = text
  parent.append(el)
  return el
}
function renderMap(nodes, relations, id) {
  const root = byId('atlas'),
    current = key(id)
  root.replaceChildren()
  const records = new Map(nodes.map((n) => [key(n.id), n]))
  const focus = records.get(current)
  const edges = relations.filter((e) => records.has(key(e.source)) && records.has(key(e.target)))
  const neighbors = new Set()
  for (const e of edges) {
    if (key(e.source) === current) neighbors.add(key(e.target))
    if (key(e.target) === current) neighbors.add(key(e.source))
  }
  const others = nodes.filter((n) => key(n.id) !== current && neighbors.has(key(n.id)))
  const chart = add(root, 'div')
  const caption = add(root, 'div', undefined, 'bar')
  const preview = add(caption, 'span')
  preview.setAttribute('aria-live', 'polite')
  const open = add(caption, 'button', 'Inspect record')
  let selected
  open.onclick = () => inspect(selected.id)
  const controls = add(root, 'div')
  function draw(start) {
    chart.replaceChildren()
    controls.replaceChildren()
    const width = Math.max(260, chart.clientWidth),
      compact = width < 580
    // Pin the inspected record across pages so high-degree nodes retain their links.
    const size = compact ? 5 : 9
    if (start == null) start = Math.floor(Math.max(0, others.indexOf(selected)) / size) * size
    const subset = [focus, ...others.slice(start, start + size)]
    const box = Math.min(300, Math.floor(width * (compact ? 0.36 : 0.32)))
    const points = new Map()
    subset.forEach((n, i) =>
      points.set(key(n.id), {
        x: i % 2 ? width - box - 5 : 5,
        y: 6 + Math.floor(i / 2) * 67,
        right: i % 2,
      }),
    )
    const visible = edges.filter((e) => points.has(key(e.source)) && points.has(key(e.target)))
    add(
      chart,
      'small',
      nodes.length +
        ' records on this page · ' +
        visible.length +
        ' links in view · Dashed lines indicate conflict or replacement',
    )
    const net = svg(chart, 'svg', {
      width: '100%',
      height: Math.ceil(subset.length / 2) * 67,
      role: 'group',
      'aria-label': 'Evidence links. Select a record to highlight its relationships.',
    })
    const marker = svg(svg(net, 'defs'), 'marker', {
      id: 'arrow',
      markerWidth: 7,
      markerHeight: 7,
      refX: 6,
      refY: 3,
      orient: 'auto',
      markerUnits: 'userSpaceOnUse',
    })
    svg(marker, 'path', { d: 'M0 0L6 3L0 6Z', fill: '#A8ACAE' })
    const links = visible.map((e) => {
      const a = points.get(key(e.source)),
        b = points.get(key(e.target))
      const x = (p) => (p.right ? p.x : p.x + box)
      const bend =
        a.right === b.right
          ? (a.right ? -1 : 1) * Math.min(width * 0.17, 40 + Math.abs(a.y - b.y) / 3)
          : 0
      const center = bend ? x(a) + bend : width / 2
      const path = svg(net, 'path', {
        d:
          'M' +
          x(a) +
          ' ' +
          (a.y + 19) +
          ' C' +
          center +
          ' ' +
          (a.y + 19) +
          ' ' +
          center +
          ' ' +
          (b.y + 34) +
          ' ' +
          x(b) +
          ' ' +
          (b.y + 34),
        'marker-end': 'url(#arrow)',
        class: /contradict|reject|supersed/i.test(e.relation) ? 'conflict' : '',
      })
      svg(
        path,
        'title',
        {},
        records.get(key(e.source)).title +
          ' → ' +
          e.relation +
          ' → ' +
          records.get(key(e.target)).title,
      )
      return { path, e }
    })
    function select(n) {
      selected = n
      const relations = []
      for (const { path, e } of links) {
        const out = key(e.source) === key(n.id),
          incoming = key(e.target) === key(n.id)
        path.classList.toggle('lit', out || incoming)
        if (out || incoming)
          relations.push(out ? e.relation + ' → #' + e.target : '#' + e.source + ' → ' + e.relation)
      }
      for (const g of net.querySelectorAll('g'))
        g.setAttribute('aria-pressed', String(g.dataset.id === key(n.id)))
      preview.replaceChildren()
      add(preview, 'b', '#' + n.id + ' · ' + n.title)
      add(preview, 'small', relations.join('   ·   ') || 'No links in view')
    }
    for (const n of subset) {
      const p = points.get(key(n.id))
      const g = svg(net, 'g', {
        transform: 'translate(' + p.x + ' ' + p.y + ')',
        role: 'button',
        tabindex: 0,
        'aria-label': n.kind + ' #' + n.id + ' ' + n.title,
        'data-id': n.id,
      })
      svg(g, 'title', {}, n.title)
      svg(g, 'rect', { width: box, height: 52, rx: 2 })
      for (const [y, label] of [
        [20, '#' + n.id + ' · ' + n.kind],
        [39, n.title],
      ]) {
        const chars = Array.from(label.slice(0, 120))
        const el = svg(g, 'text', { x: 10, y }, chars.join(''))
        if (el.getComputedTextLength() > box - 20) {
          let lo = 0,
            hi = chars.length
          while (hi - lo > 1) {
            const mid = Math.floor((lo + hi) / 2)
            if (el.getSubStringLength(0, mid) < box - 34) lo = mid
            else hi = mid
          }
          el.textContent = chars.slice(0, lo).join('') + '…'
        }
      }
      g.onclick = () => select(n)
      g.onkeydown = (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          select(n)
        }
      }
    }
    select(subset.includes(selected) ? selected : subset[0])
    if (others.length > size)
      add(controls, 'small', 'Record #' + id + ' stays visible as you page through other records.')
    pager(controls, others, start, size, draw)
  }
  research.drawMap = draw
  draw()
}
let mapWidth = 0
new ResizeObserver(([entry]) => {
  const width = entry.contentRect.width
  if (width !== mapWidth && width && research?.selected != null) research.drawMap()
  mapWidth = width
}).observe(byId('atlas'))

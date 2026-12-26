// One editor per open campaign dialog. The model catalogue can arrive after
// the operator has edited fields or switched to another repository draft.
const roles = ['mastermind', 'worker', 'analist']
const names = { mastermind: 'Mastermind', worker: 'Worker', analist: 'Analist' }
const base = 'subscription-default'
const fallback = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra']
const labels = { xhigh: 'Extra high', max: 'Max' }
const title = (v) => labels[v] || v[0].toUpperCase() + v.slice(1)
const get = (id) => document.getElementById(id)
const share = get('share-model')
const form = get('controls')
const fields = Object.fromEntries(
  roles.map((role, i) => [
    role,
    {
      row: get(role + '-profile'),
      model: i ? get(role + '-model') : form.elements.model,
      effort: get(role + '-effort'),
    },
  ]),
)
let catalog, defaults, original, expanded, fixture
const read = (role) => ({ model: fields[role].model.value, effort: fields[role].effort.value })
const current = () => Object.fromEntries(roles.map((role) => [role, read(role)]))

function levels(role, selected, changed = false) {
  const { model, effort } = fields[role]
  const reported = catalog.efforts?.[model.value]
  const available = Array.isArray(reported) && reported.length ? reported : fallback
  const options = available.map((v) => new Option(title(v), v))
  if (share.checked && defaults && role === 'mastermind' && model.value === original.model)
    options.unshift(new Option('Campaign defaults', ''))
  if (!options.some((o) => o.value === selected)) {
    if (changed) selected = available.includes('medium') ? 'medium' : available[0]
    else options.push(new Option(title(selected) + ' (unavailable)', selected))
  }
  effort.replaceChildren(...options)
  effort.value = selected
}

function draw(values) {
  const shared = share.checked
  get('sharing').hidden = fixture
  get('mastermind-heading').hidden = fixture || shared
  get('mastermind-effort').parentElement.hidden = fixture
  fields.mastermind.row.classList.toggle('single', fixture)
  for (const role of roles) {
    const { row, model, effort } = fields[role]
    const visible = role === 'mastermind' || !shared
    row.hidden = !visible
    model.disabled = !visible
    effort.disabled = fixture || !visible
    if (!visible) continue
    const value = values[role]
    const options = fixture
      ? [
          new Option('CPU only', 'fixture'),
          new Option('Offline mastermind and worker', 'native-sandbox'),
        ]
      : [
          new Option('Subscription default', base),
          ...catalog.models.filter((m) => m !== base).map((m) => new Option(m, m)),
        ]
    if (!options.some((o) => o.value === value.model))
      options.push(new Option(value.model + ' (saved)', value.model))
    model.replaceChildren(...options)
    model.value = value.model
    if (!fixture) levels(role, value.effort)
    model.setAttribute('aria-label', shared ? 'Model' : names[role] + ' model')
    effort.setAttribute('aria-label', shared ? 'Reasoning level' : names[role] + ' reasoning level')
  }
  hint()
}
function hint() {
  const note = get('model-note')
  note.textContent = fixture
    ? ''
    : share.checked && !fields.mastermind.effort.value
      ? roles.map((r) => names[r] + ' ' + defaults[r].effort).join(' · ')
      : share.checked
        ? expanded
          ? 'Using the Mastermind’s settings for all research agents.'
          : 'Applies to research turns. Chat keeps its own settings.'
        : 'Worker settings also apply to replications.'
  note.hidden = fixture
}
for (const role of roles) {
  const { model, effort } = fields[role]
  model.onchange = () => {
    if (fixture) return
    levels(role, effort.value, true)
    hint()
  }
  effort.onchange = hint
}
share.onchange = () => {
  const primary = read('mastermind')
  if (share.checked) {
    expanded = current()
    draw({ mastermind: primary })
  } else {
    const values =
      expanded &&
      expanded.mastermind.model === primary.model &&
      expanded.mastermind.effort === primary.effort
        ? expanded
        : primary.effort
          ? Object.fromEntries(roles.map((r) => [r, primary]))
          : defaults
    draw(values)
  }
}

export function restoreModels(config = {}, policy) {
  original = config
  expanded = null
  defaults = null
  share.checked = !config.agent_models
  const model = config.model || (fixture ? 'fixture' : base)
  if (!fixture && config.model && !config.effort && !config.agent_models && policy?.agent_models)
    defaults = policy.agent_models
  const effort = config.effort || (defaults ? '' : 'medium')
  draw(config.agent_models || { mastermind: { model, effort } })
}
export function startModels(mode, campaign) {
  fixture = mode === 'fixture'
  catalog = { models: [] }
  restoreModels(campaign?.config, campaign?.execution_policy)
}
export function updateModels(data) {
  catalog = data
  draw(current())
}
export function agentSettings() {
  if (fixture) return {}
  if (!share.checked) return { agent_models: current() }
  const { effort } = read('mastermind')
  return effort ? { effort } : {}
}
export function attachModels(body) {
  if (!('model' in body) || fixture) return
  for (const role of share.checked ? ['mastermind'] : roles) {
    const { model, effort } = read(role)
    const levels = catalog.efforts?.[model]
    const saved = original.agent_models?.[role] || original
    if (
      effort &&
      Array.isArray(levels) &&
      !levels.includes(effort) &&
      (saved.model !== model || saved.effort !== effort)
    ) {
      get('advanced').open = true
      fields[role].effort.focus()
      throw Error('Choose a supported reasoning level for ' + model + '.')
    }
  }
  Object.assign(body, agentSettings())
}

// Only send overrides. Empty fields inherit the registered evaluator ceiling.
const section = document.getElementById('resource-limits')
const labels = {
  cpu_milli: ['CPU (millicores)', 50],
  memory_mib: ['Memory (MiB)', 96],
  scratch_mib: ['Scratch space (MiB)', 16],
  deadline: ['Time limit (seconds)', 1],
  priority: ['Priority'],
}
export function resourceLimits(campaign) {
  const list = section.querySelector('div')
  list.replaceChildren()
  section.open = false
  section.hidden = !campaign?.capacity
  if (section.hidden) return
  const { ceiling } = campaign.capacity
  const original = campaign.config.resources || {}
  const controls = []
  for (const [key, [text, min]] of Object.entries(labels)) {
    const max = ceiling[key]
    if (max == null || (key === 'priority' && !ceiling.gpu_count)) continue
    const label = document.createElement('label')
    label.textContent = text
    const field = document.createElement(key === 'priority' ? 'select' : 'input')
    if (key === 'priority') {
      field.add(new Option('Default · ' + max, ''))
      for (const priority of ['low', 'normal', 'high']) {
        field.add(new Option(priority, priority))
        if (priority === max) break
      }
    } else {
      field.type = 'number'
      field.min = min
      field.max = max
      field.placeholder = 'Default · ' + max
    }
    field.value = original[key] ?? ''
    field.dataset.limit = key
    label.append(field)
    list.append(label)
    controls.push({ key, text, field })
  }
  section.hidden = !controls.length
  return (body) => {
    const updates = { ...original }
    const changes = []
    for (const { key, text, field } of controls) {
      const value = field.value
      if (value === String(original[key] ?? '')) continue
      if (value === '') delete updates[key]
      else updates[key] = key === 'priority' ? value : field.valueAsNumber
      changes.push(text + ' · ' + (original[key] ?? 'default') + ' → ' + (value || 'default'))
    }
    if (!changes.length) return true
    if (!confirm('Update evaluator limits for ' + campaign.name + '?\n\n' + changes.join('\n')))
      return false
    body.resources = updates
    return true
  }
}

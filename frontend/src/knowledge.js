import { request } from './session'

const get = (id) => document.getElementById(id)
function el(parent, tag, text, cls) {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  if (cls) node.className = cls
  parent.append(node)
  return node
}
function button(parent, label, fn, cls) {
  const b = el(parent, 'button', label, cls)
  b.type = 'button'
  b.onclick = fn
  return b
}

export function knowledgePanel(campaign, openEvidence) {
  const list = get('claimList'),
    detail = get('claimDetail'),
    events = get('events'),
    state = get('knowledgeState')
  const filter = get('claimFilter'),
    eventFilter = get('eventFilter')
  let closed = false,
    selection = 0,
    page = 0,
    timeline = 0
  async function read(tool, args) {
    const r = await request('/research?' + new URLSearchParams({ campaign, tool, ...args }))
    if (!r.ok) throw Error('Research record unavailable. Refresh to retry.')
    return r.json()
  }
  function editor(d, challenge = false) {
    selection++
    detail.hidden = false
    detail.replaceChildren()
    el(
      detail,
      'h3',
      challenge ? 'Challenge K' + d.id : d ? 'Propose a correction' : 'Propose a claim',
    )
    const form = el(detail, 'form')
    function field(name, label, value = '', required = true, max = 300) {
      const input = el(el(form, 'label', label), name === 'claim' ? 'textarea' : 'input')
      input.name = name
      input.maxLength = max
      input.value = value
      input.required = required
    }
    if (!challenge) {
      field('subject', 'Subject', d?.subject)
      const type = el(el(form, 'label', 'Type'), 'select')
      type.name = 'type'
      for (const t of [
        'hypothesis',
        'observation',
        'result',
        'finding',
        'constraint',
        'fact',
        'theory',
        'heuristic',
        'question',
        'assertion',
      ])
        type.add(new Option(t, t))
      type.value = d?.type || 'hypothesis'
      field('claim', 'Claim', d?.claim, true, 1600)
      field('conditions', 'Applies when', d?.conditions)
      field('source', 'Approved source key (for facts and constraints)', d?.source, false)
      field(
        'dependencies',
        'Claim IDs, comma separated',
        Object.keys(d?.dependencies || {}).join(', '),
        false,
      )
    }
    field(
      'evidence_ids',
      'Exploration record IDs, comma separated',
      challenge ? '' : d?.evidence_ids.join(', '),
      false,
    )
    const msg = el(form, 'p')
    msg.setAttribute('role', 'alert')
    const actions = el(form, 'div', null, 'bar')
    const submit = el(actions, 'button', challenge ? 'Request review' : 'Submit proposal')
    button(actions, 'Cancel', () => (d ? inspect(d.id) : (detail.hidden = true)))
    let signature, token
    form.onsubmit = async (e) => {
      e.preventDefault()
      const args = Object.fromEntries(new FormData(form))
      if (!args.source) delete args.source
      for (const key of ['evidence_ids', 'dependencies'])
        if (key in args) {
          args[key] = args[key].trim() ? args[key].split(',').map(Number) : []
          if (args[key].some((n) => !Number.isSafeInteger(n) || n < 1)) {
            msg.textContent = 'Enter positive numeric IDs.'
            return
          }
        }
      if (d) {
        args[challenge ? 'id' : 'target_id'] = d.id
        args.expected_revision = d.revision
      }
      const action = challenge ? 'knowledge.challenge' : 'knowledge.propose_update'
      const payload = { campaign, action, args }
      if (signature !== JSON.stringify(payload)) {
        signature = JSON.stringify(payload)
        token = crypto.randomUUID()
      }
      submit.disabled = true
      try {
        const r = await request('/research', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
          body: JSON.stringify({ ...payload, request: token }),
        })
        const result = await r.json()
        if (!r.ok) throw Error(result.error || 'Request declined')
        if (!closed && form.isConnected) await load(undefined, result.id)
      } catch (err) {
        msg.textContent = err.message
        submit.disabled = false
      }
    }
  }
  async function inspect(id, revision) {
    const seq = ++selection
    detail.hidden = false
    detail.textContent = 'Loading claim…'
    try {
      const { record: d } = await read('knowledge.read', revision ? { id, revision } : { id })
      if (closed || selection !== seq) return
      detail.replaceChildren()
      el(detail, 'small', `K${id} · revision ${d.revision} · ${d.type} · ${d.author}`)
      el(detail, 'h3', d.subject)
      el(detail, 'strong', d.group + ' · ' + d.status + (d.review ? ' · review requested' : ''))
      el(detail, 'p', d.claim, 'prose')
      el(detail, 'p', 'Applies when ' + d.conditions)
      el(detail, 'small', 'Base ' + d.base)
      if (d.source) el(detail, 'small', d.source + ' · ' + d.source_version)
      if (d.unmet?.length) el(detail, 'p', 'Checks pending · ' + d.unmet.join(' · '))
      if (d.challenge) {
        el(detail, 'p', 'Review · ' + d.challenge.reason)
        if (d.challenge.suggested_test)
          el(detail, 'p', 'Suggested test · ' + d.challenge.suggested_test)
        for (const ref of d.challenge.evidence_ids)
          button(detail, 'Review evidence ' + ref, () => openEvidence(ref))
      }
      if (d.pending)
        el(detail, 'p', 'Proposed revision · ' + d.pending.claim + ' · ' + d.pending.conditions)
      if (d.pending?.unmet?.length)
        el(detail, 'p', 'Revision checks · ' + d.pending.unmet.join(' · '))
      if (d.plan || d.pending?.plan)
        el(detail, 'pre', JSON.stringify(d.pending?.plan || d.plan, null, 2))
      const graph = el(detail, 'div', null, 'network')
      const evidence = el(graph, 'div')
      el(evidence, 'small', 'Evidence →')
      for (const ref of d.evidence_ids)
        button(evidence, 'Record ' + ref, () => openEvidence(ref), 'claimEdge')
      if (!d.evidence_ids.length) el(evidence, 'small', 'None cited')
      el(graph, 'div', 'K' + d.id, 'hub')
      const deps = el(graph, 'div')
      el(deps, 'small', '→ Depends on')
      for (const [key, rev] of Object.entries(d.dependencies))
        button(deps, 'K' + key + ' · r' + rev, () => inspect(key, rev), 'claimEdge')
      if (!Object.keys(d.dependencies).length) el(deps, 'small', 'No dependencies')
      if (revision) {
        button(detail, 'Current revision', () => inspect(id))
        return
      }
      const actions = el(detail, 'nav')
      if (d.status !== 'withdrawn') {
        button(actions, 'Challenge', () => editor(d, true))
        if (!d.pending) button(actions, 'Suggest correction', () => editor(d))
      }
      button(actions, 'Related claims', () => load(undefined, null, id))
      el(detail, 'h4', 'Review history')
      for (const entry of d.history) {
        const row = el(detail, 'div', null, 'reviewEntry')
        button(row, 'r' + entry.revision, () => inspect(id, entry.revision))
        el(row, 'span', entry.author + ' · ' + entry.action + ' · ' + entry.reason)
      }
    } catch (e) {
      if (!closed && seq === selection) detail.textContent = e.message
    }
  }
  async function load(before, selected, related) {
    const n = ++page
    selection++
    list.replaceChildren()
    detail.hidden = true
    state.textContent = 'Loading claims…'
    const args = Object.fromEntries([...new FormData(filter)].filter(([, v]) => v.trim()))
    if (before) args.before = before
    if (related) {
      args.related = related
      delete args.origin
    }
    try {
      const result = await read('knowledge.search', args)
      if (closed || page !== n) return
      get('newClaim').hidden = false
      state.textContent =
        (related ? 'Related to K' + related + ' · ' : '') +
        (result.items.length
          ? 'Select a claim to inspect its evidence.'
          : 'No matching claims on this page.')
      for (const [group, label] of [
        ['current', 'Current findings'],
        ['warnings', 'Warnings'],
        ['leads', 'Research leads'],
        ['history', 'Withdrawn'],
      ]) {
        const items = result.items.filter((d) => d.group === group)
        if (!items.length) continue
        el(list, 'h4', label)
        for (const d of items) {
          const row = button(
            list,
            'K' + d.id + ' · ' + d.subject,
            () => inspect(d.id),
            'claimEdge ' + group,
          )
          el(row, 'small', d.status + (d.review ? ' · review requested' : ''))
        }
      }
      if (before || related) button(list, 'First page', () => load())
      if (result.next_before)
        button(list, 'Next page', () => load(result.next_before, null, related))
      if (selected || result.items.length) await inspect(selected || result.items[0].id)
    } catch (e) {
      if (!closed && page === n) state.textContent = e.message
    }
  }
  async function showEvents(before, id) {
    const n = ++timeline
    events.textContent = 'Loading observations…'
    try {
      const query = eventFilter.elements.query.value.trim()
      const result = await read(
        id ? 'observations.inspect' : 'observations.search',
        id ? { id } : { ...(before ? { before } : {}), ...(query ? { query } : {}) },
      )
      if (closed || timeline !== n) return
      events.replaceChildren()
      if (!result.items.length)
        el(
          events,
          'p',
          id
            ? 'Observation unavailable or expired.'
            : 'No recorded events match. Earlier runs may lack structured capture.',
        )
      for (const event of result.items) {
        if (event.gap_before) el(events, 'small', 'Earlier context unavailable')
        const row = el(events, 'div', null, 'reviewEntry')
        button(row, 'Record ' + event.source, () => openEvidence(event.source))
        button(row, 'Step ' + event.step + ' · ' + event.summary, () =>
          showEvents(undefined, event.id),
        )
        el(row, 'small', event.event + ' · ' + event.created)
      }
      if (before || id) button(events, 'Back to latest', () => showEvents())
      if (result.next_before) button(events, 'Older events', () => showEvents(result.next_before))
    } catch (e) {
      if (!closed && timeline === n) events.textContent = e.message
    }
  }
  filter.reset()
  eventFilter.reset()
  get('newClaim').hidden = true
  filter.onsubmit = (e) => {
    e.preventDefault()
    load()
  }
  eventFilter.onsubmit = (e) => {
    e.preventDefault()
    showEvents()
  }
  get('newClaim').onclick = () => editor()
  const claims = get('claims'),
    observations = get('observations')
  get('browse-sources').onclick = () => {
    filter.reset()
    filter.elements.origin.value = 'import'
    if (claims.open) load()
    else claims.open = true
    filter.elements.origin.focus()
  }
  filter.elements.origin.onchange = () => load()
  let selectedClaim
  claims.ontoggle = () => {
    if (claims.open) load(undefined, selectedClaim)
  }
  observations.ontoggle = () => {
    if (observations.open) showEvents()
  }
  return {
    select(id) {
      selectedClaim = id
      claims.open = true
      requestAnimationFrame(() => {
        if (!closed) claims.scrollIntoView()
      })
    },
    refresh() {
      if (claims.open) load(undefined, selectedClaim)
      if (observations.open) showEvents()
    },
    close() {
      closed = true
      claims.open = observations.open = false
      for (const node of [list, detail, state, events]) node.replaceChildren()
    },
  }
}

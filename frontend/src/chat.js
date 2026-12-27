import { renderReply } from './chatMarkdown'
import { request } from './session'
import './chat.css'

const notes = new Map()
const composers = new Map()
function item(parent, tag, text, cls) {
  const node = document.createElement(tag)
  if (text !== undefined) node.textContent = text
  if (cls) node.className = cls
  parent.append(node)
  return node
}
function button(parent, title, fn, cls) {
  const b = item(parent, 'button', title, cls)
  b.type = 'button'
  b.onclick = fn
  return b
}
function download(text) {
  const patch = text.match(/```(?:diff|patch)\s*\n([\s\S]+?)\n```/)
  const url = URL.createObjectURL(
    new Blob([patch ? patch[1] + '\n' : text], { type: 'text/plain' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = patch ? 'arc-evaluator.patch' : 'arc-evaluator.md'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function chat(
  root,
  scope,
  {
    form,
    ready,
    close,
    resize,
    clearSelection,
    inspect,
    selected,
    applyObjective,
    applyChecks,
    guide,
    hasChecks,
  } = {},
) {
  const key = scope.draft ?? scope.campaign
  const composer = composers.get(key) ?? { text: '' }
  composers.set(key, composer)
  let snapshot
  const rows = new Map()
  root.replaceChildren()
  root.classList.add('arc-chat')
  const header = item(root, 'header')
  const title = item(header, 'div')
  item(title, 'strong', 'Chat with the mastermind')
  item(title, 'small', scope.campaign || scope.repository)
  if (resize) {
    const full = button(
      header,
      'Full screen',
      () => {
        full.textContent = resize() ? 'Restore' : 'Full screen'
      },
      'chat-size',
    )
    full.style.marginLeft = 'auto'
  }
  if (close) button(header, 'Close', close)
  const log = item(root, 'section', undefined, 'chat-log')
  log.setAttribute('aria-label', 'Conversation')
  const box = item(root, 'div', undefined, 'chat-compose')
  const activity = item(box, 'div', undefined, 'chat-activity')
  activity.hidden = true
  const spinner = item(activity, 'span', undefined, 'chat-spinner')
  spinner.setAttribute('aria-hidden', 'true')
  const phase = item(activity, 'span')
  phase.setAttribute('role', 'status')
  const metrics = item(activity, 'small')
  let active,
    cancelQueued = false
  const stop = button(activity, 'Stop reply', () => {
    if (!active || active.stop_reason) return
    if (busy) {
      cancelQueued = active.request
      stop.disabled = true
      return
    }
    call({ verb: 'cancel', request: active.request })
  })
  let campaign
  const citation = button(box, '', () => clearSelection?.())
  citation.hidden = true
  const picker = item(box, 'input')
  picker.type = 'file'
  picker.multiple = true
  picker.hidden = true
  picker.setAttribute('aria-label', 'Attach files')
  const tray = item(box, 'div', undefined, 'chat-tray')
  const input = item(box, 'textarea')
  composer.files ??= []
  function size(bytes) {
    return bytes < 1024
      ? bytes + ' B'
      : bytes < 1048576
        ? Math.ceil(bytes / 1024) + ' KiB'
        : (bytes / 1048576).toFixed(1) + ' MiB'
  }
  function quoteLabel(q) {
    return (q.role === 'user' ? 'You' : 'Mastermind') + ' · ' + q.text
  }
  function thumbnail(parent, blob) {
    const image = item(parent, 'img', undefined, 'chat-thumbnail')
    image.alt = ''
    const url = URL.createObjectURL(blob)
    image.onload = image.onerror = () => URL.revokeObjectURL(url)
    image.src = url
    parent.prepend(image)
  }
  function showDraft() {
    tray.replaceChildren()
    if (composer.reply) {
      const cancel = button(
        tray,
        '×  ' + quoteLabel(composer.reply),
        () => {
          composer.reply = null
          showDraft()
          input.focus()
        },
        'chat-quote',
      )
      cancel.title = 'Cancel reply'
      cancel.setAttribute('aria-label', 'Cancel reply')
    }
    for (const file of composer.files) {
      const remove = button(
        tray,
        file.name + ' · ' + size(file.size) + ' ×',
        () => {
          composer.files = composer.files.filter((f) => f !== file)
          showDraft()
        },
        'chat-file',
      )
      if (['image/jpeg', 'image/png', 'image/webp'].includes(file.file?.type))
        thumbnail(remove, file.file)
      remove.setAttribute('aria-label', 'Remove ' + file.name)
    }
  }
  function addFiles(files) {
    const next = [
      ...composer.files,
      ...Array.from(files, (file) => ({
        file,
        name: file.name,
        size: file.size,
        id: crypto.randomUUID(),
      })),
    ]
    if (next.length > 10 || next.reduce((sum, f) => sum + f.size, 0) > 20 * 1024 * 1024) {
      status.textContent = 'Attach up to 10 files totalling 20 MiB per message.'
      return
    }
    status.textContent = ''
    composer.files = next
    showDraft()
    input.focus()
  }
  picker.onchange = () => {
    addFiles(picker.files)
    picker.value = ''
  }
  input.onpaste = (e) => {
    if (e.clipboardData.files.length) {
      e.preventDefault()
      addFiles(e.clipboardData.files)
    }
  }
  root.ondragover = (e) => {
    if (e.dataTransfer.types.includes('Files')) e.preventDefault()
  }
  root.ondrop = (e) => {
    if (e.dataTransfer.files.length) {
      e.preventDefault()
      addFiles(e.dataTransfer.files)
    }
  }
  showDraft()
  function respond(m, role) {
    const text =
      role === 'assistant' ? m.answer : m.body || m.attachments?.map((f) => f.name).join(',') || ''
    composer.reply = { request: m.request, role, text: text.slice(0, 200) }
    showDraft()
    input.focus()
  }
  function stored(m) {
    return (m.attachments || []).map((f, index) => ({ ...f, request: m.request, index }))
  }
  function encodeFile(f) {
    if (!f.file) return { request: f.request, index: f.index }
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onerror = () => reject(Error('Could not read ' + f.name))
      reader.onload = () => resolve({ name: f.name, data: reader.result.split(',').at(-1) })
      reader.readAsDataURL(f.file)
    })
  }
  function chatHeaders() {
    const headers = { 'Content-Type': 'application/json', 'X-ARC-Control': '1' }
    if (scope.github_id) {
      headers['X-ARC-Project'] = scope.repository
      headers['X-ARC-Repository-ID'] = scope.github_id
    }
    return headers
  }
  async function downloadFile(f, preview) {
    try {
      const body = JSON.stringify({
        action: 'chat',
        ...scope,
        thread,
        verb: 'attachment',
        request: f.request,
        index: f.index,
      })
      const r = await request('/api', {
        method: 'POST',
        signal: signal.signal,
        headers: chatHeaders(),
        body,
      })
      if (!r.ok) throw Error()
      const data = await r.json()
      const raw = atob(data.data)
      const bytes = new Uint8Array(raw.length)
      for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
      if (preview) {
        thumbnail(preview.parentElement, new Blob([bytes], { type: f.image_type }))
        preview.remove()
        return
      }
      const link = document.createElement('a')
      link.download = data.name
      link.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }))
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    } catch {
      status.textContent = 'Could not download ' + f.name + '. Try again.'
    }
  }
  input.value = composer.text
  input.oninput = () => {
    composer.text = input.value
  }
  input.rows = 3
  input.placeholder = form
    ? 'What would you like to achieve?'
    : 'Ask about the research or suggest a next step…'
  input.setAttribute('aria-label', 'Message')
  const actions = item(box, 'div', undefined, 'chat-actions')
  button(actions, 'Attach', () => picker.click()).title =
    'Choose files, drop them here or paste an image · 20 MiB total'
  const objective = () =>
    send(
      'objective',
      input.value.trim() ? input.value : 'Generate the objective from our discussion.',
    )
  const draftChecks = () =>
    send('evaluator', input.value.trim() ? input.value : 'Help me set up my first evaluator.')
  const generate = form || applyObjective ? button(actions, 'Generate mission', objective) : null
  const evaluator = button(actions, 'Draft evaluator', draftChecks)
  let clarification
  const general = button(actions, 'Back to chat', () => {
    composer.general = clarification.request
    mode(snapshot.messages)
    input.focus()
  })
  general.hidden = true
  const submit = button(
    actions,
    'Send',
    () =>
      send(
        clarification ? 'evaluator' : 'question',
        input.value,
        clarification?.request,
        selected?.(),
        undefined,
        true,
      ),
    'chat-send',
  )
  function mode(messages) {
    const latest = messages.findLast((m) => m.state === 'answered')
    clarification =
      latest?.kind === 'evaluator' &&
      !latest.review &&
      latest.answer?.trimStart().startsWith('Question:') &&
      latest.request !== composer.general
        ? latest
        : null
    general.hidden = !clarification
    submit.textContent = clarification ? 'Continue evaluator' : 'Send'
    evaluator.hidden = Boolean(
      clarification || snapshot.evaluator_configured || hasChecks?.() || (!form && !applyChecks),
    )
  }
  const meter = item(box, 'small', 'Chat counts towards the campaign token budget.')
  if (form) {
    const label = item(box, 'label', 'Campaign token budget ')
    const budget = item(label, 'input')
    const target = form.elements.budget
    budget.type = 'number'
    budget.min = '0'
    budget.value = target.value
    budget.oninput = () => {
      target.value = budget.value
    }
  }
  const status = item(box, 'small')
  status.setAttribute('role', 'status')
  const retryRead = button(box, 'Refresh chat', () => call({ verb: 'read' }))
  retryRead.hidden = true
  const signal = new AbortController()
  // Only invalidate the view. Never share card contents between tabs.
  const invalidations =
    typeof BroadcastChannel === 'function' ? new BroadcastChannel('arc-suggestions') : null
  let refreshCards = false
  if (invalidations)
    invalidations.onmessage = ({ data }) => {
      if (!thread || data !== thread || signal.signal.aborted) return
      if (busy || pending) refreshCards = true
      else call({ verb: 'read' })
    }
  let timer,
    thread,
    pending = false,
    busy = false
  let blocked = false
  function lock(value) {
    busy = value
    for (const b of root.querySelectorAll(
      '.chat-actions button,.chat-review button,.retry-message',
    ))
      b.disabled =
        (blocked && !b.closest('.chat-review')) ||
        value ||
        pending ||
        !!composer.uncertain ||
        !retryRead.hidden
  }
  function suggestion(parent, m) {
    const { payload: card, version, impact } = m.suggestion
    const area = item(parent, 'section', undefined, 'chat-review suggestion')
    const titles = {
      goal: 'Change goals',
      mission: 'Draft mission',
      evaluator: 'Draft evaluator',
      guidance: 'Give guidance',
      hypothesis: 'Save hypothesis',
      investigation: 'Queue investigation',
    }
    const title =
      card.kind === 'goal'
        ? {
            focus: 'Focus on',
            add: 'Add to backlog',
            defer: 'Defer goal',
            withdraw: 'Withdraw goal',
            reopen: 'Reopen goal',
          }[card.change]
        : titles[card.kind]
    item(area, 'strong', title)
    if (impact.target) item(area, 'p', impact.target)
    const text = item(area, 'p', card.body)
    item(area, 'small', 'Why · ' + card.why)
    if (impact.queued || impact.active)
      item(
        area,
        'p',
        [
          impact.queued &&
            impact.queued + ' queued task' + (impact.queued === 1 ? '' : 's') + ' will wait.',
          impact.active &&
            impact.active +
              ' active task' +
              (impact.active === 1 ? '' : 's') +
              ' will finish without applying changes.',
        ]
          .filter(Boolean)
          .join(' '),
      )
    if (impact.paused) item(area, 'small', 'The campaign will stay paused.')
    if (impact.wakes) item(area, 'small', 'This may resume funded research.')
    if (impact.draft)
      item(area, 'small', 'Review in the form before saving. This will not start research.')
    const actions = item(area, 'div', undefined, 'chat-actions')
    const sendCard = (verb, extra = {}) => call({ verb, request: m.request, version, ...extra })
    function useDraft() {
      if (card.kind === 'evaluator') return applyChecks(JSON.parse(card.body))
      if (!form) return applyObjective(card.body)
      const field = form.elements.objective
      field.value = card.body
      field.dispatchEvent(new Event('input', { bubbles: true }))
      close()
      field.focus()
    }
    function confirmDraft() {
      if (card.kind === 'evaluator')
        return (
          !hasChecks?.() ||
          confirm('Replace the evaluator checks in the form with the displayed draft?')
        )
      const old = form?.elements.objective.value ?? dataObjective
      return (
        !old ||
        old === card.body ||
        confirm('Replace this mission draft?\\n\\n' + old + '\\n\\nWith\\n\\n' + card.body)
      )
    }
    const canUse = card.kind === 'mission' ? form || applyObjective : checksEditable && applyChecks
    if (m.review) {
      if (impact.draft && m.review === 'accepted' && canUse)
        button(actions, 'Review in form', () => {
          if (confirmDraft()) useDraft()
        })
      return
    }
    if (impact.draft && !canUse)
      item(area, 'small', 'Pause and reopen chat to review this draft in Configure.')
    else
      button(
        actions,
        impact.draft ? 'Accept into draft' : 'Accept',
        async () => {
          if (impact.draft && !confirmDraft()) return
          if ((await sendCard('accept')) && impact.draft && !signal.signal.aborted) useDraft()
        },
        'chat-send',
      )
    button(actions, 'Edit', () => {
      const field = document.createElement('textarea')
      field.setAttribute('aria-label', 'Edit suggestion')
      field.value = card.body
      field.rows = 5
      field.maxLength = card.kind === 'evaluator' ? 4000 : 2000
      text.replaceWith(field)
      const prior = Array.from(actions.childNodes)
      actions.replaceChildren()
      button(actions, 'Preview changes', () => sendCard('edit', { body: field.value }))
      button(actions, 'Cancel', () => {
        field.replaceWith(text)
        actions.replaceChildren(...prior)
      })
      field.focus()
    })
    button(actions, 'Dismiss', () => sendCard('dismiss'))
  }
  function preview(parent, m, messages) {
    const review = item(parent, 'div', undefined, 'chat-review')
    const objective = m.kind === 'objective'
    const text = m.answer
    const old = messages.find((x) => x.request === m.parent)
    if (old) {
      const compare = item(review, 'details')
      item(compare, 'summary', 'Compare with previous revision')
      item(compare, 'p', old.answer)
      let start = 0,
        end = 0
      while (start < Math.min(text.length, old.answer.length) && text[start] === old.answer[start])
        start++
      while (
        end < Math.min(text.length, old.answer.length) - start &&
        text.at(-end - 1) === old.answer.at(-end - 1)
      )
        end++
      const diff = item(compare, 'p')
      diff.append(text.slice(0, start))
      item(diff, 'del', old.answer.slice(start, old.answer.length - end))
      item(diff, 'ins', text.slice(start, text.length - end))
      if (end) diff.append(text.slice(-end))
    }
    const field = item(review, objective ? 'textarea' : 'pre')
    let selection = ''
    if (objective) {
      field.readOnly = true
      field.value = text
      field.rows = Math.min(15, Math.max(4, text.split('\n').length + Math.ceil(text.length / 65)))
    } else {
      field.tabIndex = 0
      field.textContent = text
      const capture = () => {
        const range = window.getSelection()
        selection =
          range && field.contains(range.anchorNode) && field.contains(range.focusNode)
            ? range.toString()
            : ''
      }
      field.onpointerup = field.onkeyup = capture
    }
    field.setAttribute('aria-label', objective ? 'Mission preview' : 'Evaluator preview')
    const feedback = notes.get(m.request) || { items: [], draft: '' }
    notes.set(m.request, feedback)
    const list = item(review, 'div')
    function renderNotes() {
      list.replaceChildren()
      feedback.items.forEach((note, index) => {
        const entry = item(list, 'div', note)
        button(entry, 'Remove', () => {
          feedback.items.splice(index, 1)
          renderNotes()
        })
      })
    }
    renderNotes()
    const note = item(review, 'textarea')
    note.placeholder = 'Comment on the proposal or selected text'
    note.setAttribute('aria-label', 'Annotation')
    note.value = feedback.draft
    note.oninput = () => (feedback.draft = note.value)
    function annotate() {
      if (!note.value.trim()) return
      const quote = objective ? text.slice(field.selectionStart, field.selectionEnd) : selection
      feedback.items.push((quote ? '“' + quote + '” — ' : '') + note.value.trim())
      note.value = feedback.draft = ''
      if (objective) field.setSelectionRange(0, 0)
      selection = ''
      renderNotes()
    }
    const row = item(review, 'div', undefined, 'chat-actions')
    button(row, 'Add comment', annotate)
    button(row, 'Revise with feedback', () => {
      annotate()
      if (!feedback.items.length) {
        note.focus()
        return
      }
      send(m.kind, feedback.items.join('\n'), m.request)
    })
    const stale = !objective && m.objective !== (form?.elements.objective.value ?? dataObjective)
    if (stale) item(review, 'small', 'Mission changed. Revise this evaluator before accepting.')
    if (!objective) {
      button(row, 'Download', () => download(text))
      if (!m.evaluator_digest && m.checks && applyChecks && checksEditable)
        item(
          review,
          'small',
          'Review the proposed checks in the form before saving. No check has been run.',
        )
    }
    if (!m.review) button(row, 'Reject', () => call({ verb: 'rejected', request: m.request }))
    if (stale || (objective && !form && !applyObjective)) return
    if (!objective && m.invalid_program) {
      item(
        review,
        'small',
        'This draft needs valid input paths, Python code and passing, failing and inconclusive examples. Request a revision.',
      )
      return
    }
    if (!objective && m.evaluator_digest) {
      const validated = m.validated === m.evaluator_digest
      const operation = (verb) => call({ verb, request: m.request, digest: m.evaluator_digest })
      const details = m.cases
        ? validated
          ? 'Examples matched · ' + m.cases.join(' · ')
          : 'Review the Python and examples above. Validation runs these examples offline, without campaign secrets or model calls.'
        : validated
          ? 'Check format and paths validated. No candidate has been graded.'
          : 'Validation checks the rule format and allowed file paths.'
      item(
        review,
        'p',
        snapshot.paused ? details : 'Pause research before validating and installing.',
      )
      if (snapshot.paused && !validated)
        button(row, 'Validate evaluator', () => operation('validate_evaluator'), 'chat-send')
      if (snapshot.paused && validated) {
        item(
          review,
          'small',
          'Installation sets the campaign grading rule. The mission stays unchanged and research remains paused.',
        )
        button(row, 'Accept and install', () => operation('install_evaluator'), 'chat-send')
      }
      return
    }
    button(
      row,
      objective || (m.checks && checksEditable && applyChecks) ? 'Use in form' : 'Save for review',
      async () => {
        const target = form?.elements.objective
        if (objective && (!text.trim() || text.length > (target?.maxLength ?? 2000))) {
          status.textContent = 'Revise the objective to fit the field before accepting.'
          return
        }
        if (
          objective &&
          (target?.value ?? dataObjective) !== m.objective &&
          !confirm(
            'Your objective has changed. Replace your current text?\n\n' +
              (target?.value ?? dataObjective) +
              '\n\nWith this proposal?\n\n' +
              text,
          )
        )
          return
        if (!(await call({ verb: 'accepted', request: m.request }))) return
        if (!objective && m.checks && applyChecks && checksEditable && !signal.signal.aborted) {
          applyChecks(m.checks)
          return
        }
        if (objective && !signal.signal.aborted) {
          if (!target) return applyObjective(text)
          target.value = text
          target.dispatchEvent(new Event('input', { bubbles: true }))
          close()
          target.focus()
        }
      },
      'chat-send',
    )
  }
  let checksEditable = false,
    dataObjective
  function budget(remaining, spent) {
    blocked = remaining != null && remaining <= 0
    meter.textContent = blocked
      ? 'No tokens available for new replies. History is still available.'
      : (remaining == null ? '' : remaining.toLocaleString() + ' available · ') +
        (spent ?? 0).toLocaleString() +
        ' chat tokens · Counts towards the campaign budget'
  }
  function render(data) {
    if (data.update && snapshot) {
      data = {
        ...snapshot,
        messages: snapshot.messages.map((m) =>
          m.request === data.update.request ? data.update : m,
        ),
      }
    }
    snapshot = data
    checksEditable = data.checks_editable
    if (generate) generate.hidden = !form && Boolean(data.objective || campaign?.config.objective)
    mode(data.messages)
    if (composer.retry) {
      const recorded = data.messages.some((m) => m.request === composer.retry.id)
      if (recorded) {
        if (composer.retry.files) {
          if (input.value === composer.retry.text) input.value = composer.text = ''
          composer.files = composer.files.filter((f) => !composer.retry.files.includes(f))
          if (composer.reply === composer.retry.reply) composer.reply = null
          showDraft()
        }
        composer.retry = null
      } else if (composer.uncertain)
        status.textContent = 'Message not confirmed. Send again to retry the same request.'
      composer.uncertain = false
    }
    dataObjective = data.objective
    const previous = log.scrollTop
    const end = log.scrollHeight - previous <= log.clientHeight + 80
    if (!rows.size) log.replaceChildren()
    for (const [id, row] of rows) {
      if (!data.messages.some((m) => m.request === id)) {
        row.node.remove()
        rows.delete(id)
      }
    }
    ready?.()
    thread = data.thread
    budget(data.remaining, data.spent)
    active = data.messages.find((m) => ['waiting', 'starting', 'running'].includes(m.state))
    pending = Boolean(active)
    activity.hidden = !pending
    log.setAttribute('aria-busy', String(pending))
    if (active) {
      stop.disabled = Boolean(active.stop_reason || active.settling)
      const label = active.settling
        ? 'Recording usage…'
        : active.disconnected && active.state === 'running'
          ? 'Reconnecting…'
          : active.stop_reason
            ? 'Stopping…'
            : { waiting: 'Queued…', starting: 'Preparing context…', running: 'Working…' }[
                active.state
              ]
      if (phase.textContent !== label) phase.textContent = label
      const elapsed = Math.max(0, Math.floor((Date.now() - Date.parse(active.created)) / 1000))
      metrics.textContent = [
        Number.isFinite(elapsed) ? Math.floor(elapsed / 60) + 'm ' + (elapsed % 60) + 's' : '',
        active.tool_calls ? active.tool_calls + ' tool calls' : '',
        active.observed_tokens ? active.observed_tokens.toLocaleString() + ' tokens so far' : '',
      ]
        .filter(Boolean)
        .join(' · ')
    }
    if (!data.messages.length) {
      item(log, 'strong', form ? 'Let’s define success.' : 'What would you like to know?')
      item(
        log,
        'p',
        form
          ? 'Explore the selected repository, describe your goal or ask how to measure it. Review each proposal before accepting.'
          : guide
            ? 'Ask a question or suggest a direction. Review changes here before applying them.'
            : 'Ask about previous experiments, results or evidence.',
      )
    }
    for (const m of data.messages) {
      const previousRow = rows.get(m.request)
      const revised = data.messages.some((x) => x.parent === m.request && x.state !== 'failed')
      const canRetry = m.failure && m === data.messages.at(-1)
      const earlier =
        m.kind === 'question' &&
        m.state === 'answered' &&
        m.body &&
        data.checks_editable &&
        !data.evaluator_configured
          ? data.messages.slice(0, data.messages.indexOf(m)).findLast((x) => x.state === 'answered')
          : null
      const recoverable =
        earlier?.kind === 'evaluator' &&
        earlier.answer?.trimStart().startsWith('Question:') &&
        !earlier.review &&
        !data.messages.some((x) => x.parent === earlier.request && x.state !== 'failed')
      const signature = JSON.stringify([
        m,
        revised,
        dataObjective,
        checksEditable,
        canRetry,
        data.paused,
        recoverable,
      ])
      if (previousRow?.signature === signature) continue
      const node = document.createElement('div')
      if (previousRow) previousRow.node.replaceWith(node)
      else log.append(node)
      rows.set(m.request, { node, signature })
      const sent = item(node, 'article', undefined, 'chat-human')
      item(
        sent,
        'small',
        'You · ' +
          new Date(m.created).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      )
      if (m.reply_to) {
        const q = m.reply_to
        const quote = button(
          sent,
          quoteLabel(q),
          () => {
            const target = rows
              .get(q.request)
              ?.node.querySelector(q.role === 'user' ? '.chat-human' : '.chat-reply')
            if (!target) {
              status.textContent = 'The original message is outside the loaded conversation.'
              return
            }
            target.scrollIntoView({ block: 'center' })
            target.animate(
              [
                { backgroundColor: '#834327' },
                { backgroundColor: getComputedStyle(target).backgroundColor },
              ],
              750,
            )
          },
          'chat-quote',
        )
        quote.title = quoteLabel(q)
      }
      if (m.body) item(sent, 'p', m.body)
      for (const f of stored(m)) {
        const save = button(
          sent,
          '↓ ' + f.name + ' · ' + size(f.size),
          () => downloadFile(f),
          'chat-file',
        )
        save.title = 'Download ' + f.name
        if (f.image_type) {
          const wrapper = item(sent, 'div')
          const preview = button(
            wrapper,
            'Preview ' + f.name,
            async () => {
              preview.disabled = true
              await downloadFile(f, preview)
              preview.disabled = false
            },
            'chat-file',
          )
        }
      }
      button(sent, 'Reply', () => respond(m, 'user'), 'chat-respond')
      if (m.guidance) button(sent, 'Guidance saved · #' + m.guidance, () => inspect?.(m.guidance))
      const reply = item(node, 'article', undefined, 'chat-reply')
      item(
        reply,
        'small',
        { objective: 'Mission', evaluator: 'Evaluator', question: 'Mastermind' }[m.kind] +
          (m.review ? ' · ' + m.review : '') +
          (m.tokens ? ' · ' + m.tokens.toLocaleString() + ' tokens' : ''),
      )
      if (m.state === 'unknown' || m.stop_reason || (m.state === 'failed' && m.observed_tokens)) {
        const reason =
          {
            cancelled: 'Stopped by you.',
            inactive: 'No progress for five minutes.',
            budget: 'Chat allowance reached.',
          }[m.stop_reason] || 'Reply interrupted.'
        item(
          reply,
          'small',
          reason +
            (m.state === 'unknown'
              ? ' Usage unconfirmed. ' +
                (m.reserved || 0).toLocaleString() +
                ' tokens held. New messages use the remaining budget.'
              : '') +
            (m.answer ? ' Partial response below.' : ''),
          'chat-notice',
        )
      }
      if (m.failure && m.state === 'failed' && !m.tokens && !m.reserved) {
        item(reply, 'p', m.answer || 'Chat did not start.')
        reply.classList.add('chat-failed')
        item(reply, 'small', 'No tokens charged · Your message is saved.')
        if (canRetry) {
          button(
            reply,
            'Retry',
            () => send(m.kind, m.body, m.parent, m.selected, m),
            'retry-message',
          )
          button(reply, 'Edit message', () => {
            if (
              ((input.value && input.value !== m.body) ||
                composer.files.length ||
                composer.reply) &&
              !confirm('Replace the current draft?')
            )
              return
            composer.files = stored(m)
            composer.reply = m.reply_to
            showDraft()
            input.value = composer.text = m.body
            input.focus()
          })
        }
      }
      if (m.state === 'unknown') {
        if (m.checking) item(reply, 'small', 'Checking usage receipt…')
        else
          button(reply, 'Check usage receipt', () =>
            call({ verb: 'check_receipt', request: m.request }),
          )
      }
      const open =
        m.state === 'answered' &&
        m.kind !== 'question' &&
        (!m.review || (m.evaluator_digest && !m.installed)) &&
        !m.answer.trimStart().startsWith('Question:') &&
        !revised
      if (open) preview(reply, m, data.messages)
      else {
        const answer = m.answer?.split('\n```arc-suggestion')[0]
        if (!m.failure && answer) renderReply(reply, answer)
        else if (!m.failure && m.state !== 'unknown')
          item(
            reply,
            'p',
            {
              waiting: 'Waiting for capacity…',
              starting: 'Reading context…',
              running: 'Thinking…',
            }[m.state] || 'No reply',
          )
        if (m.review === 'accepted' && m.kind === 'objective' && applyObjective)
          button(reply, 'Review objective in form', () => applyObjective(m.answer))
        if (m.review === 'accepted' && m.kind === 'evaluator') {
          item(
            reply,
            'small',
            m.installed
              ? 'Evaluator installed. Research requires separate approval.'
              : 'Saved for review. Apply and validate separately before registration.',
          )
          if (
            checksEditable &&
            applyChecks &&
            m.checks &&
            m.objective === (form?.elements.objective.value ?? dataObjective)
          )
            button(reply, 'Review checks in form', () => applyChecks(m.checks))
          button(reply, 'Download evaluator', () => download(m.answer))
        }
      }
      if (m.state === 'answered' && m.answer)
        button(reply, 'Reply', () => respond(m, 'assistant'), 'chat-respond')
      if (recoverable) {
        const recover = item(reply, 'div', undefined, 'chat-review')
        item(
          recover,
          'small',
          'This answer was sent as general chat. Continue with your original evaluator brief. This uses chat tokens.',
        )
        button(recover, 'Resume evaluator draft', () => send('evaluator', m.body, earlier.request))
      }
      if (m.suggestion && m.state === 'answered' && m.review !== 'rejected') suggestion(reply, m)
      if (m.sources?.length) {
        const list = item(reply, 'details')
        list.open = !!previousRow?.node.querySelector('.chat-reply > details')?.open
        item(
          list,
          'summary',
          'Context · ' + m.sources.length + (m.sources.length === 1 ? ' source' : ' sources'),
        )
        for (const ref of m.sources) {
          if (ref.node && inspect)
            button(list, '#' + ref.node + ' ' + ref.title, () => inspect(ref.node))
          else if (ref.path) {
            const a = item(list, 'a', ref.path + ':' + ref.line + ' · ' + ref.commit.slice(0, 7))
            a.href =
              'https://github.com/' +
              data.repository +
              '/blob/' +
              ref.commit +
              '/' +
              ref.path.split('/').map(encodeURIComponent).join('/') +
              '#L' +
              ref.line
            a.target = '_blank'
            a.rel = 'noopener noreferrer'
          }
        }
      }
    }
    if (end) log.scrollTop = log.scrollHeight
    else log.scrollTop = previous
    const tracking = active?.request ?? data.messages.find((m) => m.checking)?.request
    if (tracking)
      timer = setTimeout(() => call({ verb: 'read', tracking }), scope.github_id ? 2200 : 1000)
  }
  async function call(payload, files = []) {
    if (signal.signal.aborted || busy) return false
    clearTimeout(timer)
    lock(true)
    if (payload.verb === 'send') {
      activity.hidden = false
      phase.textContent = 'Sending…'
      metrics.textContent = ''
      stop.disabled = true
    }
    status.textContent = ''
    if (payload.verb === 'validate_evaluator') status.textContent = 'Validating evaluator…'
    if (payload.verb === 'install_evaluator') status.textContent = 'Installing evaluator…'
    const headers = chatHeaders()
    let rejected = false
    try {
      if (files.length) {
        headers['X-ARC-Attachments'] = '1'
        payload.attachments = await Promise.all(files.map(encodeFile))
        if (signal.signal.aborted) return false
      }
      const body = JSON.stringify({ action: 'chat', ...scope, thread, ...payload })
      if (payload.verb === 'send') composer.uncertain = true
      const r = await request('/api', { method: 'POST', signal: signal.signal, headers, body })
      rejected = r.status >= 400 && r.status < 500 && ![408, 429].includes(r.status)
      if (rejected && payload.verb === 'send') composer.uncertain = false
      if (r.status === 413)
        throw Error('This request is too large. Split the message or annotations and try again.')
      const data = await r.json().catch(() => ({}))
      if (!r.ok) throw Error(data.error || 'Chat unavailable. Reopen to retry.')
      if (!data.update && !Array.isArray(data.messages)) throw Error('Invalid chat response.')
      retryRead.hidden = true
      if (signal.signal.aborted) return false
      render(data)
      if (
        ['accept', 'dismiss', 'edit', 'install_evaluator', 'validate_evaluator'].includes(
          payload.verb,
        )
      )
        invalidations?.postMessage(thread)
      return true
    } catch (e) {
      if (!signal.signal.aborted) {
        status.textContent = e.message
        if (rejected && payload.verb === 'read') {
          activity.hidden = true
          retryRead.hidden = false
        } else if (
          pending ||
          composer.uncertain ||
          !snapshot ||
          payload.tracking ||
          e.message.includes('already pending')
        ) {
          activity.hidden = false
          phase.textContent = composer.uncertain
            ? 'Checking whether your message arrived…'
            : 'Reconnecting…'
          if (!active) stop.disabled = true
          timer = setTimeout(() => call({ verb: 'read' }), payload.verb === 'send' ? 250 : 2500)
        }
      }
      return false
    } finally {
      lock(false)
      if (!pending && !composer.uncertain && snapshot) activity.hidden = true
      const queued = cancelQueued
      cancelQueued = false
      if (queued && active?.request === queued && !active.stop_reason)
        call({ verb: 'cancel', request: queued })
      else if (refreshCards && !pending && !signal.signal.aborted) {
        refreshCards = false
        call({ verb: 'read' })
      }
    }
  }
  async function send(kind, body, parent, record = selected?.(), retry, fromComposer = false) {
    const draft = (!parent || fromComposer) && !retry
    const files = retry ? stored(retry) : draft ? composer.files : []
    const reply = retry ? retry.reply_to : draft ? composer.reply : null
    if (
      blocked ||
      (!body.trim() && !files.length) ||
      busy ||
      pending ||
      composer.uncertain ||
      !retryRead.hidden
    )
      return
    const budget = Number(form?.elements.budget.value)
    if (form && budget <= 0) {
      status.textContent = 'Set a campaign token budget before sending a message.'
      return
    }
    const payload = {
      verb: 'send',
      kind,
      body,
      parent,
      selected: record,
      objective: form?.elements.objective.value,
      budget: form ? budget : undefined,
    }
    if (kind === 'question' && composer.general) payload.general = true
    if (reply) payload.reply_to = { role: reply.role, request: reply.request }
    const signature = JSON.stringify([payload, files.map((f) => f.id ?? [f.request, f.index])])
    if (signature !== composer.retry?.signature)
      composer.retry = {
        signature,
        id: crypto.randomUUID(),
        text: input.value,
        files: draft ? files : null,
        reply,
      }
    if (await call({ ...payload, request: composer.retry.id }, files)) {
      log.scrollTop = log.scrollHeight
    }
  }
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault()
      submit.click()
    }
  }
  call({ verb: 'read' })
  input.focus({ preventScroll: true })
  const dispose = () => {
    root.ondragover = root.ondrop = null
    invalidations?.close()
    signal.abort()
    clearTimeout(timer)
    root.replaceChildren()
  }
  dispose.update = (c, full, record) => {
    campaign = c
    if (generate) generate.hidden = c.desired !== 'paused' || !!c.config.objective
    citation.hidden = !record
    if (record) citation.textContent = 'Including record #' + record + ' · Remove ×'

    if (snapshot && !pending) {
      budget(
        c.capacity_status?.available ?? c.admission?.remaining ?? snapshot.remaining,
        snapshot.spent,
      )
      lock(busy)
    }
    const resizeButton = root.querySelector('.chat-size')
    if (resizeButton) resizeButton.textContent = full ? 'Restore' : 'Full screen'
  }
  return dispose
}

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
  const input = item(box, 'textarea')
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
  const objective = () =>
    send(
      'objective',
      input.value.trim() ? input.value : 'Generate the objective from our discussion.',
    )
  const draftChecks = () =>
    send('evaluator', input.value.trim() ? input.value : 'Help me set up my first evaluator.')
  const generate = form || applyObjective ? button(actions, 'Generate mission', objective) : null
  const evaluator = button(actions, 'Draft evaluator', draftChecks)
  const submit = button(actions, 'Send', () => send('question', input.value), 'chat-send')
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
    const field = item(review, 'textarea')
    field.readOnly = true
    field.value = text
    field.rows = Math.min(15, Math.max(4, text.split('\n').length + Math.ceil(text.length / 65)))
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
    note.placeholder = 'Select a passage above or comment on the whole proposal'
    note.setAttribute('aria-label', 'Annotation')
    note.value = feedback.draft
    note.oninput = () => (feedback.draft = note.value)
    function annotate() {
      if (!note.value.trim()) return
      const quote = text.slice(field.selectionStart, field.selectionEnd)
      feedback.items.push((quote ? '“' + quote + '” — ' : '') + note.value.trim())
      note.value = feedback.draft = ''
      field.setSelectionRange(0, 0)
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
      if (m.checks && applyChecks && checksEditable)
        item(
          review,
          'small',
          'Review the proposed checks in the form before saving. No check has been run.',
        )
    }
    button(row, 'Reject', () => call({ verb: 'rejected', request: m.request }))
    if (stale || (objective && !form && !applyObjective)) return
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
    evaluator.hidden = Boolean(
      data.evaluator_configured || hasChecks?.() || (!form && !applyChecks),
    )
    if (composer.retry) {
      const recorded = data.messages.some((m) => m.request === composer.retry.id)
      if (recorded) {
        if (input.value === composer.retry.text) input.value = composer.text = ''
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
      const signature = JSON.stringify([m, revised, dataObjective, checksEditable, canRetry])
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
      item(sent, 'p', m.body)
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
          button(reply, 'Retry', () => send(m.kind, m.body, m.parent, m.selected), 'retry-message')
          button(reply, 'Edit message', () => {
            if (input.value && input.value !== m.body && !confirm('Replace the current draft?'))
              return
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
        !m.review &&
        !m.answer.startsWith('Question:') &&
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
            'Saved for review. Apply and validate separately before registration.',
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
  async function call(payload) {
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
    const headers = { 'Content-Type': 'application/json', 'X-ARC-Control': '1' }
    if (scope.github_id) {
      headers['X-ARC-Project'] = scope.repository
      headers['X-ARC-Repository-ID'] = scope.github_id
    }
    let rejected = false
    try {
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
      if (['accept', 'dismiss', 'edit'].includes(payload.verb)) invalidations?.postMessage(thread)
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
  async function send(kind, body, parent, record = selected?.()) {
    if (blocked || !body.trim() || busy || pending || composer.uncertain || !retryRead.hidden)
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
    const signature = JSON.stringify(payload)
    if (signature !== composer.retry?.signature)
      composer.retry = {
        signature,
        id: crypto.randomUUID(),
        text: parent || body !== input.value ? '' : input.value,
      }
    if (await call({ ...payload, request: composer.retry.id })) {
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

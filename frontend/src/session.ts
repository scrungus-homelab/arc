import { writable } from 'svelte/store'

export const admin = writable(false)
export let githubApp = ''
export let owner = ''
let csrf = ''
let ended = false
let timer: number
let checking: Promise<boolean> | undefined

function expire(keepDraft = true) {
  if (ended) return
  const edit = document.querySelector<HTMLFormElement>('dialog[open] form')
  const budget = edit?.dataset.budgetCampaign
  const draft = keepDraft && edit && owner ? Array.from(new FormData(edit).entries()) : []
  ended = true
  clearTimeout(timer)
  csrf = ''
  const link = document.createElement('a')
  link.href = '/_arc/login'
  link.textContent = 'Sign in to ARC'
  const card = document.createElement('main')
  card.className = 'session-gate'
  const title = document.createElement('h1')
  title.textContent = keepDraft ? 'Session ended' : 'Signed out'
  const help = document.createElement('p')
  help.textContent = draft.length
    ? budget
      ? 'Sign in in a new tab, then return here to review your budget change.'
      : 'Sign in in a new tab, then return here to copy your draft.'
    : 'Sign in to reopen your workspace.'
  card.append(title, help, link)
  document.body.replaceChildren(card)
  document.body.hidden = false
  if (!draft.length) return

  // Never replay a write or retain a request ID.
  link.target = '_blank'
  link.rel = 'noopener noreferrer'
  const recover = document.createElement('button')
  recover.textContent = 'View draft after signing in'
  help.setAttribute('role', 'status')
  let retry = 0
  const restore = async () => {
    if (recover.disabled || recover.hidden || !draft.length || document.hidden) return
    recover.disabled = true
    try {
      const result = await fetch('/_arc/session', {
        cache: 'no-store',
        redirect: 'error',
        signal: AbortSignal.timeout(12000),
      })
      if (!result.ok) {
        help.textContent = 'Finish signing in to ARC in the new tab, then return here.'
        return
      }
      const current = await result.json()
      const text = document.createElement('pre')
      const ttl = Date.parse(current.expires) - Date.now()
      if (!current.id || !(ttl > 0)) throw Error()
      if (document.hidden) return
      clearInterval(retry)
      if (current.id === owner) {
        const amount = draft.find(([name]) => name === 'budget')?.[1]
        if (budget && typeof amount === 'string' && /^\d+$/.test(amount)) {
          // Rebuild from current server data after the same workspace signs back in.
          try {
            sessionStorage.setItem(
              'arc.pendingBudget',
              JSON.stringify({ owner, campaign: budget, amount, until: Date.now() + 60000 }),
            )
            location.reload()
            return
          } catch {
            // Storage may be unavailable in private browsing. Offer the text below.
          }
        }
        help.textContent = 'Copy your draft before reopening ARC.'
        recover.hidden = true
        text.textContent = draft
          .filter(([name, value]) => name !== 'request' && typeof value === 'string' && value)
          .map(([name, value]) => name + ' — ' + value)
          .join('\n')
        card.append(text)
        const hide = () => {
          text.remove()
          recover.hidden = false
          help.textContent = 'Verify your session to view your draft again.'
          window.removeEventListener('blur', hide)
          clearTimeout(expiry)
        }
        const expiry = window.setTimeout(hide, ttl)
        window.addEventListener('blur', hide)
      } else {
        help.textContent = 'Draft discarded because the account changed.'
        draft.length = 0
        recover.remove()
      }
    } catch {
      help.textContent = 'Could not verify your session. Please try again.'
    } finally {
      recover.disabled = false
    }
  }
  recover.onclick = restore
  window.addEventListener('focus', restore)
  document.addEventListener('visibilitychange', restore)
  link.onclick = () => {
    clearInterval(retry)
    retry = window.setInterval(restore, 2500)
    const active = retry
    window.setTimeout(() => clearInterval(active), 300000)
  }
  card.append(recover)
}

// A cookie can rotate in another tab. Only adopt a session for this workspace.
async function checkSession() {
  const response = await fetch('/_arc/session', {
    cache: 'no-store',
    redirect: 'error',
    signal: AbortSignal.timeout(12000),
  })
  if (ended || response.status === 401 || response.status === 403) return false
  if (!response.ok) throw Error('Session check unavailable')
  const session = await response.json()
  const remaining = Date.parse(session.expires) - Date.now()
  if (ended || !session.id || !session.csrf || !(remaining > 0)) return false
  if (owner && owner !== session.id) {
    expire(false)
    return false
  }
  csrf = session.csrf
  githubApp =
    session.github === true && /^[a-z0-9-]{1,100}$/.test(session.githubApp ?? '')
      ? session.githubApp
      : ''
  admin.set(session.admin === true)
  owner = session.id
  clearTimeout(timer)
  timer = window.setTimeout(resume, remaining)
  return true
}

async function waitForSession() {
  let delay = 750
  let notice: HTMLElement | undefined
  try {
    while (!ended) {
      try {
        return await checkSession()
      } catch {
        if (ended) return false
        // Keep the existing view private and intact during a router rollout.
        if (!notice) {
          document.body.hidden = true
          notice = document.createElement('main')
          notice.className = 'session-gate'
          notice.setAttribute('role', 'status')
          notice.textContent = 'Reconnecting to ARC… This tab will keep your draft.'
          document.documentElement.append(notice)
        }
        await new Promise((resolve) => setTimeout(resolve, delay))
        delay = Math.min(5000, delay * 2)
      }
    }
    return false
  } finally {
    notice?.remove()
    if (notice && !ended) document.body.hidden = false
  }
}

function verify() {
  checking ??= waitForSession().finally(() => {
    checking = undefined
  })
  return checking
}

async function resume() {
  if (ended) return
  document.body.hidden = true
  if (!(await verify())) expire()
  document.body.hidden = false
}

export async function initializeSession() {
  if (!document.documentElement.hasAttribute('data-routed')) return true
  if (!(await verify())) {
    expire()
    return false
  }
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) void resume()
  })
  return true
}

export async function request(path: string, options: RequestInit = {}) {
  if (ended) throw Error('Signed out')
  if (!owner) return fetch(path, options)
  if (checking) throw Error('Checking ARC session')
  const headers = new Headers(options.headers)
  const sent = csrf
  headers.set('X-ARC-CSRF', sent)
  const run = () => fetch(path, { ...options, headers, redirect: 'error' })
  let response = await run()
  if (!ended && (response.status === 401 || response.status === 403)) {
    if (!(await verify())) expire()
    else if (sent !== csrf && ['GET', 'HEAD'].includes((options.method ?? 'GET').toUpperCase())) {
      headers.set('X-ARC-CSRF', csrf)
      response = await run()
    }
    // An upstream 401 may concern GitHub or Codex. Only the session endpoint
    // can establish that the ARC login ended.
  }
  if (ended) throw Error('Sign in again')
  return response
}

export async function logout() {
  try {
    const response = await request('/_arc/logout', { method: 'POST' })
    if (!response.ok) throw Error()
    expire(false)
  } catch {
    if (!ended) window.alert('Logout failed. Please retry.')
  }
}

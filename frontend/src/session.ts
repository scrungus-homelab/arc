export let githubApp = ''
export let owner = ''
let csrf = ''
let ended = false

function expire(keepDraft = true) {
  if (ended) return
  const edit = document.querySelector<HTMLFormElement>('dialog[open] form')
  const draft = keepDraft && edit && owner ? Array.from(new FormData(edit).entries()) : []
  ended = true
  csrf = ''
  const link = document.createElement('a')
  link.href = '/_arc/login'
  link.textContent = 'Sign in to ARC'
  document.body.replaceChildren(link)
  if (!draft.length) return

  // Keep text in this tab only. Never restore an actionable form or request ID.
  link.target = '_blank'
  link.rel = 'noopener noreferrer'
  const recover = document.createElement('button')
  recover.textContent = 'View draft after signing in'
  recover.onclick = async () => {
    recover.disabled = true
    try {
      const result = await fetch('/_arc/session', { cache: 'no-store', redirect: 'error' })
      if (!result.ok) return
      const current = await result.json()
      const text = document.createElement('pre')
      const ttl = Date.parse(current.expires) - Date.now()
      if (current.id === owner && ttl > 0) {
        text.textContent = draft
          .filter(([name, value]) => name !== 'request' && typeof value === 'string' && value)
          .map(([name, value]) => name + ' — ' + value)
          .join('\n')
        window.setTimeout(() => text.remove(), ttl)
        window.addEventListener('blur', () => text.remove(), { once: true })
      } else text.textContent = 'Draft discarded because the account changed.'
      draft.length = 0
      recover.replaceWith(text)
    } catch {
      recover.textContent = 'Retry draft verification'
    } finally {
      recover.disabled = false
    }
  }
  document.body.append(recover)
}

export async function initializeSession() {
  if (!document.documentElement.hasAttribute('data-routed')) return true
  try {
    const response = await fetch('/_arc/session', { cache: 'no-store' })
    if (!response.ok) throw Error()
    const session = await response.json()
    const remaining = Date.parse(session.expires) - Date.now()
    if (!session.id || !session.csrf || !(remaining > 0)) throw Error()
    csrf = session.csrf
    githubApp =
      session.github === true && /^[a-z0-9-]{1,100}$/.test(session.githubApp ?? '')
        ? session.githubApp
        : ''
    owner = session.id
    window.setTimeout(() => expire(), remaining)
    window.addEventListener('pageshow', (event) => {
      if (event.persisted) expire()
    })
    return true
  } catch {
    expire()
    return false
  }
}

export async function request(path: string, options: RequestInit = {}) {
  if (ended) throw Error('Signed out')
  if (!owner) return fetch(path, options)
  const headers = new Headers(options.headers)
  headers.set('X-ARC-CSRF', csrf)
  const response = await fetch(path, { ...options, headers, redirect: 'error' })
  if (response.status === 401 || response.status === 403) expire()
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

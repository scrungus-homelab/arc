export let owner = ''
let csrf = ''
let ended = false

function expire() {
  ended = true
  csrf = ''
  const link = document.createElement('a')
  link.href = '/_arc/login'
  link.textContent = 'Sign in to ARC'
  document.body.replaceChildren(link)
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
    owner = session.id
    window.setTimeout(expire, remaining)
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
    expire()
  } catch {
    if (!ended) window.alert('Logout failed. Please retry.')
  }
}

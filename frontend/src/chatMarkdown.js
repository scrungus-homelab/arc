import MarkdownIt from 'markdown-it'

// Treat repository and model text as untrusted. Never load remote images or
// resolve relative paths against the signed-in dashboard.
const markdown = new MarkdownIt({ html: false, breaks: true })
markdown.validateLink = (url) => /^https?:\/\//i.test(url)
markdown.renderer.rules.image = (tokens, index) => markdown.utils.escapeHtml(tokens[index].content)

export function renderReply(parent, text) {
  const body = document.createElement('div')
  body.className = 'chat-markdown'
  body.innerHTML = markdown.render(text)
  for (const link of body.querySelectorAll('a')) {
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
  }
  for (const table of body.querySelectorAll('table')) {
    const scroll = document.createElement('div')
    scroll.className = 'chat-table'
    table.replaceWith(scroll)
    scroll.append(table)
  }
  for (const pre of body.querySelectorAll('pre')) {
    const code = pre.querySelector('code')
    const block = document.createElement('div')
    block.className = 'chat-code'
    const bar = document.createElement('div')
    bar.textContent = code.className.replace(/^language-/, '') || 'text'
    const copy = document.createElement('button')
    copy.type = 'button'
    copy.textContent = 'Copy code'
    copy.setAttribute('aria-live', 'polite')
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(code.textContent)
        copy.textContent = 'Copied'
      } catch {
        window.getSelection()?.selectAllChildren(code)
        copy.textContent = 'Copy manually'
      }
      setTimeout(() => (copy.textContent = 'Copy code'), 2000)
    }
    bar.append(copy)
    pre.replaceWith(block)
    block.append(bar, pre)
  }
  parent.append(body)
}

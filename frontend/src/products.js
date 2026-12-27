import { request } from './session'

// The session controls the workspace. Each client stays bound to one campaign.
export function dataProducts(campaign) {
  async function get(tool, args) {
    const query = new URLSearchParams({ campaign, tool: 'data.' + tool })
    for (const [key, value] of Object.entries(args))
      if (value != null) query.set(key, String(value))
    const response = await request('/research?' + query)
    if (!response.ok) throw Error('Data unavailable. Refresh to check published versions.')
    return response.json()
  }
  return {
    status: (name) => get('status', { name }),
    list: (after) => get('list', { after }),
    describe: (name, version) => get('describe', { name, version }),
    versions: (name, before) => get('versions', { name, before }),
    async get(name, { version, columns, cursor, filters } = {}) {
      if (!filters) return get('read', { name, version, columns: columns?.join(','), cursor })
      const response = await request('/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ARC-Control': '1' },
        body: JSON.stringify({
          campaign,
          tool: 'data.read',
          name,
          version,
          columns,
          cursor,
          filters,
        }),
      })
      if (!response.ok) throw Error('Check the selected version and filters.')
      return response.json()
    },
    compare: (name, from, version, cursor) =>
      get('compare', { name, from_version: from, version, cursor }),
  }
}

function el(parent, tag, text) {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  parent.append(node)
  return node
}
function button(parent, label, run) {
  const node = el(parent, 'button', label)
  node.type = 'button'
  node.onclick = run
  return node
}

export function productPanel(campaign, inspect) {
  const api = dataProducts(campaign)
  const root = document.getElementById('products')
  let generation = 0
  function close() {
    generation++
    root.replaceChildren()
  }
  async function render(load, draw) {
    close()
    const current = generation
    el(root, 'p', 'Loading data products…').role = 'status'
    try {
      const value = await load()
      if (current !== generation) return
      root.replaceChildren()
      draw(value)
    } catch {
      if (current !== generation) return
      root.replaceChildren()
      el(root, 'p', 'Data unavailable. Check for updated versions.').role = 'alert'
      button(root, 'Refresh products', () => list())
    }
  }
  function list(after) {
    return render(
      () => api.list(after),
      ({ items, next_after }) => {
        const header = el(root, 'div')
        el(header, 'h2', 'Data products')
        button(header, 'Refresh products', () => list())
        if (!items.length) {
          el(
            root,
            'p',
            'No tables published yet. Reviewed datasets will appear here when released to this campaign.',
          )
          return
        }
        el(
          root,
          'p',
          'Published tables may contain experimental results. Check the source before drawing conclusions.',
        )
        for (const item of items) {
          const card = el(root, 'article')
          button(card, item.name, () => preview(item.name, item.version))
          el(
            card,
            'span',
            'v' +
              item.version +
              ' · ' +
              item.row_count.toLocaleString() +
              ' rows · Published ' +
              new Date(item.published).toLocaleString(),
          )
        }
        if (next_after) button(root, 'More products', () => list(next_after))
      },
    )
  }
  function versions(name, before) {
    return render(
      () => api.versions(name, before),
      ({ items, next_before }) => {
        button(root, 'All products', () => list())
        el(root, 'h2', name)
        if (!items.length) el(root, 'p', 'No versions available.')
        for (const item of items) {
          const card = el(root, 'article')
          button(card, 'Version ' + item.version, () => preview(name, item.version))
          el(
            card,
            'span',
            item.row_count.toLocaleString() +
              ' rows · Published ' +
              new Date(item.published).toLocaleString(),
          )
        }
        if (next_before) button(root, 'Older versions', () => versions(name, next_before))
      },
    )
  }
  function preview(name, version, cursors = [undefined]) {
    return render(
      () =>
        Promise.all([
          api.describe(name, version),
          api.get(name, { version, cursor: cursors.at(-1) }),
          api.status(name).catch(() => ({ unavailable: true })),
        ]),
      ([{ product }, { rows, next_cursor }, { refresh, unavailable }]) => {
        const nav = el(root, 'div')
        button(nav, 'All products', () => list())
        button(nav, 'Version history', () => versions(name))
        el(root, 'h2', name + ' · v' + version)
        el(
          root,
          'p',
          product.row_count.toLocaleString() +
            ' rows · Schema ' +
            product.schema_version +
            ' · Published ' +
            new Date(product.published).toLocaleString(),
        )
        if (product.input) {
          const input = product.input
          const from = el(root, 'div')
          el(from, 'span', 'Derived from')
          button(from, input.name + ' · v' + input.version, () =>
            preview(input.name, input.version),
          )
          if (unavailable) el(root, 'p', 'Refresh status unavailable.')
          if (refresh) {
            const schedule = {
              hourly: 'Hourly',
              daily: 'Daily',
              after_evaluation: 'After evaluation',
            }[refresh.schedule]
            const state = refresh.disabled ? 'disabled' : !refresh.runnable ? 'paused' : 'active'
            const last = refresh.finished ? ' · ' + new Date(refresh.finished).toLocaleString() : ''
            el(
              root,
              'p',
              schedule +
                ' refresh · ' +
                state +
                ' · Last run: ' +
                (refresh.state || 'pending') +
                last,
            )
          }
        }
        const source = el(root, 'div')
        if (product.snapshot)
          el(source, 'span', 'External snapshot · SHA-256 ' + product.digest.slice(0, 12) + '…')
        else button(source, 'Source report #' + product.report, () => inspect(product.report))
        el(source, 'span', 'Publication does not verify the result.')
        const scroll = el(root, 'section')
        scroll.tabIndex = 0
        scroll.setAttribute('aria-label', 'Table preview')
        const table = el(scroll, 'table')
        const head = el(el(table, 'thead'), 'tr')
        for (const col of product.columns)
          el(head, 'th', col.name + (col.unit ? ' (' + col.unit + ')' : '')).scope = 'col'
        const body = el(table, 'tbody')
        for (const row of rows) {
          const tr = el(body, 'tr')
          for (const col of product.columns) el(tr, 'td', row[col.name] ?? '—')
        }
        if (!rows.length) el(root, 'p', 'This version has no rows.')
        const pager = el(root, 'div')
        if (cursors.length > 1)
          button(pager, 'Previous rows', () => preview(name, version, cursors.slice(0, -1)))
        if (next_cursor)
          button(pager, 'Next rows', () => preview(name, version, [...cursors, next_cursor]))
      },
    )
  }
  return { open: () => list(), close }
}

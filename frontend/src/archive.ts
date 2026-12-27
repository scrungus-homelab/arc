export type Row = {
  strategy: string
  regime: string
  timeframe: string
  settlements: number
  net: number
  period: string
  conditions: string
}
export function csv(text: string) {
  const rows: string[][] = []
  let row: string[] = [],
    s = '',
    quote = false
  for (let i = 0; i <= text.length; i++) {
    const c = text[i] ?? '\n'
    if (c === '"') {
      if (quote && text[i + 1] === '"') {
        s += '"'
        i++
      } else quote = !quote
    } else if (!quote && (c === ',' || c === '\n')) {
      row.push(s.trim())
      s = ''
      if (c === '\n') {
        if (row.some(Boolean)) rows.push(row)
        row = []
      }
    } else s += c
  }
  if (quote || rows.length < 2) throw Error('Incomplete CSV')
  const headers = rows.shift()!.map((k) => k.toLowerCase().replace(/\W+/g, '_'))
  if (new Set(headers).size !== headers.length) throw Error('Duplicate columns')
  return rows.map((r) => {
    if (r.length !== headers.length) throw Error('Uneven columns')
    return Object.fromEntries(headers.map((h, i) => [h, r[i]]))
  })
}
export function parseRows(rows: Record<string, unknown>[], file: string): Row[] {
  return rows.map((r, i) => {
    const get = (...keys: string[]) =>
      String(keys.map((k) => r[k]).find((x) => x != null && String(x).trim()) ?? '').trim()
    const strategy = get('strategy', 'strategy_id', 'rule', 'bot', 'id'),
      regime = get('regime', 'market_regime') || 'All',
      timeframe = get('timeframe', 'horizon', 'duration', 'window') || 'Unspecified'
    const n = get('settlements', 'settled', 'n_settled'),
      v = get('net', 'net_profit', 'net_pnl', 'net_usd', 'pnl_net')
    const settlements = Number(n),
      net = Number(v)
    if (
      !strategy ||
      !n ||
      !v ||
      !Number.isSafeInteger(settlements) ||
      settlements < 0 ||
      !Number.isFinite(net)
    )
      throw Error('Missing strategy, settlements or net at row ' + (i + 1))
    return {
      strategy,
      regime,
      timeframe,
      settlements,
      net,
      period: get('period', 'date', 'as_of', 'snapshot') || file,
      conditions: get('conditions', 'profile', 'execution') || 'Unspecified',
    }
  })
}
export async function read(file: File) {
  if (file.size > 32_000_000) throw Error('File exceeds 32 MB')
  const stream = file.name.endsWith('.gz')
    ? file.stream().pipeThrough(new DecompressionStream('gzip'))
    : file.stream()
  const reader = stream.getReader(),
    decoder = new TextDecoder('utf-8', { fatal: true })
  let out = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    out += decoder.decode(value, { stream: true })
    if (out.length > 32_000_000) {
      await reader.cancel()
      throw Error('Extract exceeds 32 million characters')
    }
  }
  return out + decoder.decode()
}
export type Gate = {
  id: string
  question: string
  decision: string
  details: Record<string, unknown>
  links: string[]
}
export function parseGates(json: any): Gate[] {
  const list = json?.gates ?? json?.questions ?? json
  if (!Array.isArray(list) || !list.length) throw Error('Expected a question register')
  const ids = new Set(list.map((g) => String(g.id)))
  return list.map((g) => {
    if (!g.id || !g.question || !g.decision) throw Error('Missing question, identifier or decision')
    const { id, question, decision, ...details } = g
    const links: string[] = Array.isArray(g.parents)
      ? g.parents.map(String).filter((x: string) => ids.has(x) && x !== id)
      : []
    if (json.through_utc) details.register_cutoff = json.through_utc
    if (json.revision) details.register_revision = json.revision
    return {
      id: String(id),
      question: String(question),
      decision: String(decision),
      details,
      links,
    }
  })
}

export function rankings(json: any): Row[] {
  return json.rankings.flatMap((page: any) => {
    if (!page.utc || !Array.isArray(page.rank)) throw Error('Ranking snapshot missing UTC or rows')
    return parseRows(
      page.rank.map((r: any) => ({ ...r, period: page.utc, conditions: 'Historical ranking' })),
      String(page.utc),
    )
  })
}

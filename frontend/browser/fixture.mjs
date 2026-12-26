// Browser-only data. No requests to a controller, Git provider or model.
import { createHash } from 'node:crypto'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { once } from 'node:events'

const digest = (value) => createHash('sha256').update(String(value)).digest('hex')
const observed = '2026-12-22T22:34:51.042Z'
const framework = 'rel-2026.12.22-r4'
const data = [
  [
    'dendrite',
    'dendrite-engine',
    'running',
    1420800,
    2000000,
    'Reduce speculative decoding tree verification latency below 11.5 ms p99 across multi-GPU inference workers without degrading token acceptance rate.',
  ],
  [
    'jev',
    'jev-validator',
    'blocked',
    1148000,
    1000000,
    'Zero-alloc streaming JSON-schema validation pipeline.',
  ],
  [
    'marrow-jit',
    'marrow-jit',
    'running',
    480000,
    1500000,
    'Register allocation coalescing for fused tensor kernels.',
  ],
  [
    'talon-sched',
    'talon-sched',
    'paused',
    620000,
    1000000,
    'Work-stealing scheduler tail latency bounds.',
  ],
  [
    'kestrel-kv',
    'kestrel-kv',
    'completed',
    780000,
    1200000,
    'LSM compaction write amplification reduction under Zipfian load.',
  ],
]
export function overview() {
  const campaigns = data.map(([name, repo, activity, spent, budget], i) => {
    const sha = digest(name).slice(0, 40)
    return {
      name,
      repository: 'org/' + repo,
      mode: 'subscription',
      activity,
      spent,
      budget,
      desired: activity === 'running' ? 'running' : activity === 'completed' ? 'stopped' : 'paused',
      config: {
        objective: data[i][5],
        model: 'subscription-default',
        turns: 100,
      },
      package: sha,
      revision: 5,
      eligible: i === 3,
      approved: 5,
      key_registered: true,
      blockers: i === 1 ? ['Token allowance exceeded'] : [],
      ceiling: budget,
      unknowns: i === 1 ? 1 : 0,
      waived_unknowns: 0,
      history_counts: { decision: 42, evaluation: 18 },
      source_digest: digest(repo),
      upstream: {
        updated: observed,
        observed: sha,
        integrated: digest(repo).slice(0, 40),
        research: digest(i).slice(0, 40),
      },
      capacity: {
        effective: { cpu_milli: 4000, memory_mib: 8192 },
        ceiling: { cpu_milli: 4000, memory_mib: 8192, priority: 'normal' },
      },
    }
  })
  const work = [0, 0, 2, 1, 0, 3, 2, 1, 4].map((index, i) => {
    const state = [
      'finished',
      'submitted',
      'dispatching',
      'failed',
      'finished',
      'reserved',
      'finished',
      'finished',
      'finished',
    ][i]
    const created = new Date(Date.parse(observed) - 14000 - i * 510000).toISOString()
    return {
      campaign: campaigns[index].name,
      created,
      updated: created,
      state,
      release: framework,
      operation: digest(i).slice(0, 8) + '-e8e9-4d73-90c9-' + digest(i).slice(8, 20),
      agents: i === 1 ? { mastermind: 'finished', worker: 'submitted' } : null,
      evidence: state === 'finished' ? digest('receipt' + i) : null,
    }
  })
  return {
    campaigns,
    work,
    framework,
    fixtures: false,
    subscription: 'configured',
    sandbox: true,
    audit: [
      {
        cursor: '1',
        campaign: 'talon-sched',
        action: 'pause',
        created: observed,
        prior: { desired: 'running' },
        current: { desired: 'paused' },
      },
    ],
    older: { work: null, audit: null },
    gpu: [],
    fleet: {
      observed,
      controller_ready: true,
      agents: 1482,
      token_reservation: 18400,
      reserved: 4,
      oldest_seconds: 73,
      unresolved: 2,
    },
    profile: {
      action: 'Subscription configured',
      verified: observed,
      campaign: 'dendrite',
      role: 'worker',
      state: 'finished',
      updated: observed,
    },
  }
}

export function topology(campaign, size = 38, shape = 'branch') {
  const running = ['dendrite', 'marrow-jit'].includes(campaign)
  const nodes = [],
    edges = []
  for (let id = 1; id <= size; id++) {
    const root = id === 1 || (shape === 'components' && id % 100 === 1)
    const active = running && !root && (id === 31 || id === 37)
    nodes.push({
      id,
      kind: root
        ? 'objective'
        : active
          ? 'investigation'
          : ['hypothesis', 'observation', 'finding'][id % 3],
      status: active ? 'active' : 'open',
      active,
    })
    if (root) continue
    const start = shape === 'components' ? Math.floor((id - 1) / 100) * 100 : 0
    const target =
      shape === 'lineage' ? id - 1 : shape === 'wide' ? 1 : start + Math.floor((id - start) / 2)
    edges.push({ source: id, target, relation: 'derived_from' })
    if (shape === 'dense' && id > 6) {
      for (let k = 1; k <= 3; k++) edges.push({ source: id, target: id - k, relation: 'supports' })
    } else if (shape === 'branch' && id % 5 === 0) {
      edges.push({ source: id, target: id - 2, relation: 'tests' })
    }
    if (shape === 'components' && id % 100 === 0)
      edges.push({ source: start + 1, target: id, relation: 'refines' })
  }
  return {
    campaign,
    version: 1,
    nodes: nodes.reverse(),
    edges: edges.reverse(),
    truncated: false,
  }
}

const mime = {
  html: 'text/html',
  js: 'text/javascript',
  css: 'text/css',
  woff2: 'font/woff2',
  svg: 'image/svg+xml',
}
export async function serve() {
  const state = {
    api: overview(),
    graph: (campaign) => topology(campaign),
    writes: [],
    failed: false,
  }
  const server = createServer(async (req, res) => {
    const { pathname, searchParams } = new URL(req.url, 'http://localhost')
    res.setHeader(
      'Content-Security-Policy',
      "default-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
    )
    res.setHeader('Content-Type', 'application/json')
    res.setHeader('Cache-Control', 'no-store')
    if (state.research && pathname === '/research' && req.method === 'GET')
      return res.end(JSON.stringify(state.research(searchParams)))
    if (state.chat && pathname === '/api' && req.method === 'POST') {
      let body = ''
      for await (const part of req) body += part
      const data = JSON.parse(body)
      if (data.action === 'chat') return res.end(JSON.stringify(state.chat(data)))
    }
    if (req.method === 'POST' && pathname === '/models' && req.headers['x-arc-control'] === '1')
      return res.end(JSON.stringify(state.models ?? { models: ['demo'] }))
    if (req.method === 'POST' && pathname === '/package-review') {
      let body = ''
      for await (const part of req) body += part
      const c = state.api.campaigns.find((item) => item.name === JSON.parse(body).name)
      return res.end(JSON.stringify({ main: c.package, package: c.package, paths: [], total: 0 }))
    }
    if (req.method !== 'GET') {
      state.writes.push(pathname)
      return res.writeHead(405).end('{}')
    }
    if (pathname === '/api')
      return state.failed ? res.writeHead(503).end('{}') : res.end(JSON.stringify(state.api))
    if (pathname === '/topology') {
      const payload = JSON.stringify(state.graph(searchParams.get('campaign')))
      const tag = '"' + digest(payload) + '"'
      res.setHeader('ETag', tag)
      if (req.headers['if-none-match'] === tag) return res.writeHead(304).end()
      return res.end(payload)
    }
    if (pathname === '/favicon.ico') return res.writeHead(204).end()
    const file = pathname === '/' ? '/index.html' : pathname
    if (file === '/index.html' || /^\/assets\/[\w.-]+\.(js|css|woff2|svg)$/.test(file)) {
      try {
        const bytes = await readFile(new URL('../dist' + file, import.meta.url))
        res.setHeader('Content-Type', mime[file.split('.').pop()])
        return res.end(bytes)
      } catch {}
    }
    res.writeHead(404).end('{}')
  })
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  return {
    state,
    url: 'http://127.0.0.1:' + server.address().port,
    close: () => server.close(),
  }
}

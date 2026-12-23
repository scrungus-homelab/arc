import { describe, expect, it, vi } from 'vitest'
import { layoutGraph, type Graph, type Layout } from '../src/layout'

const node = (id: number) => ({ id, kind: 'finding', status: 'recorded', active: false })
const edge = (source: number, target: number, relation = 'derived_from') => ({
  source,
  target,
  relation,
})
const positions = (layout: Layout) => layout.nodes.map(({ id, x, y, z }) => [id, x, y, z])

function fixture(size: number, shape = 'tree'): Graph {
  const nodes = Array.from({ length: size }, (_, i) => node(i + 1))
  const edges: Graph['edges'] = []
  for (let i = 2; i <= size; i++) {
    if (shape === 'components' && i % 7 === 1) continue
    const parent =
      shape === 'chain' || shape === 'components' ? i - 1 : shape === 'star' ? 1 : Math.floor(i / 2)
    edges.push(edge(i, parent))
    if (shape === 'dense') {
      for (let j = 1; j <= Math.min(i - 1, 8); j++) edges.push(edge(i - j, i, 'supports'))
    }
  }
  if (shape === 'cycle') edges.push(edge(1, size))
  return { nodes, edges }
}

describe('campaign topology', () => {
  it('handles empty and isolated snapshots without fabricating links', () => {
    expect(layoutGraph(fixture(0))).toEqual({ nodes: [], edges: [] })
    expect(positions(layoutGraph(fixture(1)))).toEqual([[1, 0, 0, 0]])
  })

  it('preserves directed cycles, merges, loops, multiplicity and sparse IDs', () => {
    const graph = {
      nodes: [node(50), node(1), node(700), node(31)],
      edges: [edge(50, 1), edge(50, 1), edge(50, 31), edge(31, 1), edge(1, 50), edge(1, 1)],
    }
    const result = layoutGraph(graph)
    expect(result.edges).toEqual(graph.edges)
    expect(result.nodes.map((n) => n.degree)).toEqual([6, 2, 4, 0])
    const reversed = layoutGraph({
      nodes: [...graph.nodes].reverse(),
      edges: [...graph.edges].reverse(),
    })
    expect(reversed.nodes).toEqual(result.nodes)
    expect(graph.nodes[0]).toEqual(node(50))
  })

  it('keeps a lineage intact when contradictory cross-links appear', () => {
    const chain = fixture(38, 'chain')
    const before = layoutGraph(chain)
    chain.edges.push(edge(38, 1, 'contradicts'), edge(18, 7, 'supports'))
    expect(positions(layoutGraph(chain))).toEqual(positions(before))
  })

  it('keeps previous edge snapshots intact when the caller appends in place', () => {
    const graph = fixture(3)
    const before = layoutGraph(graph)
    graph.edges.push(edge(3, 2, 'supports'))
    const after = layoutGraph(graph, before)
    expect(before.edges).toHaveLength(2)
    expect(after.nodes.map((n) => n.degree)).toEqual([2, 2, 2])
    expect(positions(after)).toEqual(positions(before))
  })

  it('pins all retained nodes through a merge, growth, activity change and deletion', () => {
    const start = layoutGraph(fixture(38, 'components'))
    const next = fixture(100, 'components')
    next.edges.push(edge(8, 1, 'continues'))
    const grown = layoutGraph(next, start)
    expect(positions(grown).slice(0, 38)).toEqual(positions(start))
    next.nodes[1] = { ...node(2), active: true, status: 'running' }
    const active = layoutGraph(next, grown)
    expect(positions(active)).toEqual(positions(grown))
    expect(active.nodes[1]).toMatchObject(next.nodes[1])
    expect(grown.nodes[1].active).toBe(false)
    expect(layoutGraph(fixture(38, 'components'), active)).toEqual(start)
  })

  it('branches in three dimensions with legible depth and projected separation', () => {
    const { nodes } = layoutGraph(fixture(38))
    for (const axis of ['x', 'y', 'z'] as const) {
      const values = nodes.map((n) => n[axis])
      expect(Math.max(...values) - Math.min(...values)).toBeGreaterThan(2)
    }
    expect(
      new Set(nodes.map((n) => [Math.round(n.x * 2.5), Math.round(n.y * 2.5)].join())).size,
    ).toBeGreaterThan(32)
  })

  it.each(['chain', 'star', 'components', 'cycle', 'dense'])(
    'scales iteratively for %s',
    (shape) => {
      let previous: Layout | undefined
      for (const size of [1, 38, 100, 1000, 10000]) {
        const graph = fixture(size, shape)
        const start = performance.now()
        const result = layoutGraph(graph)
        const cold = performance.now() - start
        const update = performance.now()
        const grown = layoutGraph(graph, previous)
        const incremental = performance.now() - update
        if (size === 10000) console.info(shape, { cold, incremental })
        for (const layout of [result, grown]) {
          expect(layout.nodes.every((n) => Number.isFinite(n.x + n.y + n.z))).toBe(true)
          expect(new Set(layout.nodes.map((n) => [n.x, n.y, n.z].join())).size).toBe(size)
          expect(layout.edges).toEqual(graph.edges)
        }
        previous = grown
      }
    },
  )

  it('coalesces queued worker requests and never pins a different campaign', async () => {
    vi.useFakeTimers()
    const worker = { postMessage: vi.fn(), onmessage: (_: { data: unknown }) => {} }
    vi.stubGlobal('self', worker)
    try {
      await import('../src/layout.worker')
      const send = (campaign: string, sequence: number, graph: Graph) =>
        worker.onmessage({ data: { campaign, sequence, graph } })
      send('a', 1, fixture(10))
      send('a', 3, fixture(10, 'star'))
      send('a', 2, fixture(10))
      vi.runAllTimers()
      expect(worker.postMessage).toHaveBeenCalledTimes(1)
      expect(worker.postMessage).toHaveBeenCalledWith({
        campaign: 'a',
        sequence: 3,
        layout: layoutGraph(fixture(10, 'star')),
      })
      send('b', 1, fixture(10))
      vi.runAllTimers()
      expect(worker.postMessage).toHaveBeenLastCalledWith({
        campaign: 'b',
        sequence: 1,
        layout: layoutGraph(fixture(10)),
      })
    } finally {
      vi.unstubAllGlobals()
      vi.useRealTimers()
    }
  })
})

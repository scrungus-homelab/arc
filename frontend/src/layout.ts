export type Graph = {
  nodes: { id: number; kind: string; status: string; active: boolean }[]
  edges: { source: number; target: number; relation: string }[]
}

type Point = { x: number; y: number; z: number }
type Vertex = Graph['nodes'][number] & Point & { degree: number }
export type Layout = { nodes: Vertex[]; edges: Graph['edges'] }

const golden = Math.PI * (3 - Math.sqrt(5))
const priority = new Map([
  ['continues', 0],
  ['derived_from', 1],
  ['refines', 1],
  ['investigates', 2],
  ['motivated_by', 2],
  ['reproduces', 2],
  ['combines', 3],
  ['tests', 3],
  ['depends_on', 3],
  ['supersedes', 3],
])

// ARC links usually point back in time. Build an undirected spanning forest
// only for placement, favouring lineage over incidental evidence cross-links.
// Rendering always gets the original, directed multigraph.
function backbone(nodes: Vertex[], edges: Graph['edges']) {
  const index = new Map(nodes.map((n, i) => [n.id, i]))
  const links = nodes.map((): number[] => [])
  const roots = Int32Array.from(nodes, (_, i) => i)
  const sizes = new Int32Array(nodes.length).fill(1)
  function find(i: number) {
    while (roots[i] !== i) {
      roots[i] = roots[roots[i]]
      i = roots[i]
    }
    return i
  }
  const candidates = []
  for (const edge of edges) {
    const a = index.get(edge.source)
    const b = index.get(edge.target)
    if (a === undefined || b === undefined) continue
    nodes[a].degree++
    nodes[b].degree++
    if (a !== b)
      candidates.push({
        rank: priority.get(edge.relation) ?? 4,
        older: Math.min(a, b),
        newer: Math.max(a, b),
      })
  }
  // For a merge, prefer the most recent predecessor within a priority tier.
  candidates.sort((a, b) => a.rank - b.rank || a.newer - b.newer || b.older - a.older)
  for (const { older, newer } of candidates) {
    let a = find(older)
    let b = find(newer)
    if (a === b) continue
    if (sizes[a] < sizes[b]) [a, b] = [b, a]
    roots[b] = a
    sizes[a] += sizes[b]
    links[older].push(newer)
    links[newer].push(older)
  }
  // Leave room for distinct component silhouettes at overview scale.
  const components = roots.reduce((n, root, i) => n + Number(i === root), 0)
  const spacing = 2.4 + Math.min(10, Math.sqrt(nodes.length / Math.max(1, components)))
  return { links, spacing }
}

// Stable angular jitter independent of input ordering and campaign activity.
function noise(id: number) {
  let x = Math.imul(id ^ (id >>> 16), 0x45d9f3b)
  x = Math.imul(x ^ (x >>> 16), 0x45d9f3b)
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296
}

// Prefer an empty projected cell in the initial view, then allow depth
// separation. A column floor bounds search even for pathological fan-out.
class Space {
  private columns = new Map<string, Set<number>>()
  private floor = new Map<string, number>()

  place(node: Vertex, p: Point, pinned = false) {
    const phase = node.id * golden
    for (let i = 0; i <= 24; i++) {
      const radius = 0.24 * Math.sqrt(i)
      const angle = phase + i * golden
      const x = p.x + radius * Math.cos(angle)
      const y = p.y + radius * Math.sin(angle)
      const key = Math.round(x * 2.5) + ',' + Math.round(y * 2.5)
      const occupied = this.columns.get(key)
      if (!pinned && occupied && i < 9) continue
      const z = i === 24 ? (this.floor.get(key) ?? p.z) - 0.6 : p.z
      const layer = Math.round(z * 2)
      if (!pinned && occupied?.has(layer)) continue
      const layers = occupied ?? new Set<number>()
      layers.add(layer)
      this.columns.set(key, layers)
      this.floor.set(key, Math.min(this.floor.get(key) ?? z, z))
      Object.assign(node, { x, y, z })
      return
    }
  }
}

// +Y up. The trunk bends gently, forks inherit their parent's heading,
// and successive siblings unfurl in a widening golden-angle spiral.
function shoot(parent: Vertex, child: Vertex, heading: number, slot: number, depth: number) {
  const jitter = noise(child.id) - 0.5
  // Turn the second fork toward the side with more projected separation.
  // This keeps nearly edge-on stems from hiding their immediate siblings.
  let turn = golden * slot
  if (depth > 1 && slot === 1) {
    const bend = 1.3 + 0.52 * noise(parent.id)
    const offset = (sign: number) => Math.abs(Math.cos(heading + sign * bend) - Math.cos(heading))
    turn = offset(1) > offset(-1) ? bend : -bend
  }
  // A shallow spiral ramp keeps long lineages readable. Both the descent
  // and curvature ease off with depth, so a chain widens as it grows.
  const pitch = Math.min(1, Math.sqrt(10 / depth))
  const angle = heading + turn + (0.58 * jitter + 0.16) * pitch
  const spread = Math.sqrt(slot)
  const reach = (depth === 1 ? 0.95 : 0.68) + 0.42 * spread + 0.32 * jitter
  return {
    angle,
    x: parent.x + Math.cos(angle) * reach,
    y: parent.y - pitch * (0.88 + 0.62 * jitter + 0.24 * spread),
    z: parent.z + Math.sin(angle) * reach,
  }
}

export function layoutGraph(graph: Graph, previous?: Layout): Layout {
  const saved = new Map(previous?.nodes.map((n) => [n.id, n]))
  if (
    graph.nodes.length === saved.size &&
    graph.nodes.every((n) => saved.has(n.id)) &&
    previous &&
    graph.edges.length === previous.edges.length &&
    graph.edges.every((e, i) => {
      const old = previous.edges[i]
      return e.source === old.source && e.target === old.target && e.relation === old.relation
    })
  ) {
    const updates = new Map(graph.nodes.map((n) => [n.id, n]))
    return {
      nodes: previous.nodes.map((n) => ({ ...n, ...updates.get(n.id) })),
      edges: previous.edges,
    }
  }
  const nodes = graph.nodes.map((n) => ({ ...n, degree: 0, x: 0, y: 0, z: 0 }))
  nodes.sort((a, b) => a.id - b.id)
  const { links, spacing } = backbone(nodes, graph.edges)
  const space = new Space()
  for (const node of nodes) {
    const old = saved.get(node.id)
    if (old) space.place(node, old, true)
  }
  const visited = new Uint8Array(nodes.length)
  const queue: number[] = []
  const depth = new Int32Array(nodes.length)
  const heading = new Float64Array(nodes.length)
  let component = 0
  let cursor = 0
  for (let root = 0; root < nodes.length; root++) {
    if (visited[root]) continue
    const phase = component * golden
    const distance = spacing * Math.sqrt(component++)
    const start = {
      x: distance * Math.cos(phase),
      y: distance * Math.sin(phase),
      z: 0.28 * distance * Math.sin(2 * phase),
    }
    if (!saved.has(nodes[root].id)) space.place(nodes[root], start)
    heading[root] = 0.25 + 0.6 * (noise(nodes[root].id) - 0.5)
    visited[root] = 1
    queue.push(root)
    while (cursor < queue.length) {
      const i = queue[cursor++]
      const parent = nodes[i]
      let slot = 0
      for (const j of links[i]) {
        if (visited[j]) continue
        const child = nodes[j]
        visited[j] = 1
        depth[j] = depth[i] + 1
        if (!saved.has(child.id)) {
          const target = shoot(parent, child, heading[i], slot, depth[j])
          space.place(child, target)
          heading[j] = target.angle
        } else {
          heading[j] = Math.atan2(child.z - parent.z, child.x - parent.x)
        }
        queue.push(j)
        slot++
      }
    }
  }
  return { nodes, edges: graph.edges.map((edge) => ({ ...edge })) }
}

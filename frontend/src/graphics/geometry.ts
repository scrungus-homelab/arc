import type { Layout } from '../layout'

export function unchanged(a: Layout, b: Layout) {
  return (
    a === b ||
    (a.nodes.length === b.nodes.length &&
      a.edges.length === b.edges.length &&
      a.nodes.every((p, i) => {
        const q = b.nodes[i]
        return (
          p.id === q.id &&
          p.x === q.x &&
          p.y === q.y &&
          p.z === q.z &&
          p.active === q.active &&
          p.degree === q.degree &&
          p.kind === q.kind &&
          p.status === q.status
        )
      }) &&
      a.edges.every((e, i) => {
        const f = b.edges[i]
        return e.source === f.source && e.target === f.target && e.relation === f.relation
      }))
  )
}

// Each instance carries two endpoints, a tapered radius in cell units and a
// semantic marker. Reduce curve subdivisions before sacrificing any links.
export function geometry(
  { nodes, edges }: Layout,
  strandStart?: (offset: number, steps: number, source: number, target: number) => void,
) {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const steps = edges.length < 150 ? 24 : edges.length < 750 ? 6 : edges.length < 2500 ? 2 : 1
  const strands = steps === 24 ? 5 : 1
  const data = new Float32Array((nodes.length + steps * strands * edges.length) * 8)
  let i = 0
  function emit(
    x: number,
    y: number,
    z: number,
    u: number,
    v: number,
    w: number,
    r: number,
    mark: number,
  ) {
    data[i++] = x
    data[i++] = y
    data[i++] = z
    data[i++] = u
    data[i++] = v
    data[i++] = w
    data[i++] = r
    data[i++] = mark
  }
  for (const e of edges) {
    const a = byId.get(e.source),
      b = byId.get(e.target)
    if (!a || !b) continue
    const dx = b.x - a.x,
      dy = b.y - a.y,
      dz = b.z - a.z
    // A local orthonormal frame around the link keeps the helix attached
    // under rotation. The envelope closes at both real endpoints.
    const length = Math.hypot(dx, dy, dz) || 1
    const planar = Math.hypot(dx, dy)
    const nx = planar ? -dy / planar : 1,
      ny = planar ? dx / planar : 0
    const bx = (-ny * dz) / length,
      by = (nx * dz) / length,
      bz = planar / length
    const seed = a.id * 71 + b.id * 113
    const fine = ['tests', 'supports', 'contradicts'].includes(e.relation)
    const bend = Math.sin(seed) * 0.2
    const span = Math.min(length, 2.6)
    const width = steps === 24 ? 1.03 + 0.36 * Math.log2(1 + Math.max(a.degree, b.degree)) : 0.36
    for (let strand = 0; strand < (fine ? 1 : strands); strand++) {
      strandStart?.(i, steps, a.id, b.id)
      let x = a.x,
        y = a.y,
        z = a.z
      for (let k = 1; k <= steps; k++) {
        const t = k / steps
        const envelope = 4 * t * (1 - t) * span
        const phase = seed + 7 * t + (Math.PI * strand) / 2
        const twist = strand ? 0.165 : 0.035
        const side = envelope * (bend + twist * Math.cos(phase))
        const lift = envelope * (0.11 * Math.cos(seed) + twist * Math.sin(phase))
        const u = a.x + dx * t + side * nx + lift * bx
        const v = a.y + dy * t + side * ny + lift * by
        const w = a.z + dz * t + lift * bz
        const radius = fine ? 0.28 : strand ? 0.38 : width * (0.65 + 0.35 * t)
        // Negative values carry a short falloff along an active endpoint.
        // Only positive values represent nodes. Never tint an entire link.
        const tip =
          steps < 6 || fine || strand
            ? 0
            : Math.max(0, a.active ? 1 - (3 * (k - 1)) / steps : 0, b.active ? 1 - 3 * (1 - t) : 0)
        emit(x, y, z, u, v, w, radius, tip ? -tip : 0)
        x = u
        y = v
        z = w
      }
    }
  }
  for (const n of nodes) {
    const hub = n.degree >= 4
    const r = nodes.length === 1 ? 5 : nodes.length > 500 ? 0.48 : hub ? 2.7 : n.active ? 2.1 : 1.45
    emit(n.x, n.y, n.z, n.x, n.y, n.z, r, n.active ? 3 : hub ? 2 : 1)
  }
  return data.subarray(0, i)
}

export class Camera {
  yaw = 0
  pitch = 0
  zoom = 1
  right = new Float32Array(4)
  up = new Float32Array(4)
  depth = new Float32Array(4)
  private scale = 0
  private centerX = 0
  private centerY = 0
  reset() {
    this.yaw = this.pitch = 0
    this.zoom = 1
    this.scale = 0
  }
  // Orthographic framing avoids magnifying near hubs over their neighbours.
  frame({ nodes }: Layout, width: number, height: number, dt: number) {
    const c = Math.cos(this.yaw),
      s = Math.sin(this.yaw),
      p = Math.cos(this.pitch),
      q = Math.sin(this.pitch)
    let left = Infinity,
      bottom = Infinity,
      far = Infinity,
      right = -Infinity,
      top = -Infinity,
      near = -Infinity
    for (const n of nodes) {
      const x = c * n.x + s * n.z,
        z = c * n.z - s * n.x,
        y = p * n.y - q * z,
        d = q * n.y + p * z
      left = Math.min(x, left)
      right = Math.max(x, right)
      bottom = Math.min(y, bottom)
      top = Math.max(y, top)
      near = Math.max(d, near)
      far = Math.min(d, far)
    }
    const span = Math.max(right - left, top - bottom, near - far, 1e-3)
    const scale =
      0.81 *
      Math.min(
        width / Math.max(right - left, span * 0.32),
        height / Math.max(top - bottom, span * 0.32),
      )
    // Snap large discontinuities (especially the first edge after a singleton).
    const mix =
      this.scale && dt && this.scale < scale * 1.25 && this.scale > scale * 0.5
        ? 1 - Math.exp(-dt * 6)
        : 1
    this.scale += (scale - this.scale) * mix
    this.centerX += ((left + right) * 0.5 - this.centerX) * mix
    this.centerY += ((bottom + top) * 0.5 - this.centerY) * mix
    const k = this.scale * this.zoom,
      l = 0.78 / Math.max(near - far, span * 0.38)
    this.right.set([k * c, 0, k * s, width / 2 - k * this.centerX])
    this.up.set([k * q * s, k * p, -k * q * c, height / 2 - k * this.centerY])
    this.depth.set([-l * p * s, l * q, l * p * c, 0.5 - (l * (far + near)) / 2])
  }
}

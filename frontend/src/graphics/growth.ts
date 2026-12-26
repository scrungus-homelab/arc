import { geometry } from './geometry'
import type { Layout } from '../layout'

function smooth(t: number) {
  const u = Math.max(0, Math.min(1, t))
  return u * u * (3 - 2 * u)
}

// The worker supplies nodes in creation order. Keep the final camera and curve
// samples fixed, including the helix winding of links pointing back in time.
export function growth(layout: Layout) {
  const size = layout.nodes.length
  const gap = Math.min(400, 7000 / Math.max(1, size - 1))
  const index = new Map(layout.nodes.map((n, i) => [n.id, i]))
  const roots = new Set(index.keys())
  for (const edge of layout.edges) {
    if (index.has(edge.source) && index.has(edge.target) && edge.source !== edge.target)
      roots.delete(Math.max(edge.source, edge.target))
  }
  // Independent seeds can sprout in parallel. A child never grows out of empty space.
  const birth = layout.nodes.map((n, i) => i * gap + (roots.has(n.id) ? 0 : 850))
  const duration = (size - 1) * gap + 1450
  const paths: { offset: number; steps: number; reverse: boolean; start: number; end: number }[] =
    []
  const full = geometry(layout, (offset, steps, source, target) => {
    const reverse = source > target
    const older = index.get(Math.min(source, target))!
    const newer = index.get(Math.max(source, target))!
    const end = birth[newer]
    paths.push({ offset, steps, reverse, start: Math.max(birth[older], end - 850), end })
  })
  const nodeOffset = full.length - size * 8
  const buffer = new Float32Array(full.length)
  const arrivals = [...birth].sort((a, b) => a - b)
  return {
    duration,
    count(ms: number) {
      let i = 1
      while (i < size && arrivals[i] <= ms) i++
      return i
    },
    // Reuse a single upload buffer. Completed strands are copied in bulk.
    at(ms: number) {
      if (ms >= duration) return full
      let out = 0
      for (const { offset, steps, reverse, start, end } of paths) {
        if (ms < start) continue
        if (ms >= end + 300) {
          buffer.set(full.subarray(offset, offset + steps * 8), out)
          out += steps * 8
          continue
        }
        const progress = end === start ? 1 : smooth((ms - start) / (end - start))
        const reach = progress * steps
        for (let j = 0; j < reach; j++) {
          const i = offset + (reverse ? steps - 1 - j : j) * 8
          const from = i + (reverse ? 3 : 0),
            to = i + (reverse ? 0 : 3)
          const t = Math.min(1, reach - j)
          for (let axis = 0; axis < 3; axis++) {
            const a = full[from + axis]
            buffer[out + axis] = a
            buffer[out + 3 + axis] = a + (full[to + axis] - a) * t
          }
          const age = Math.max(0, ms - end) + (progress - j / steps) * (end - start)
          const tip =
            (1 - smooth((reach - j - 1) / Math.max(1, steps * 0.22))) *
            (1 - smooth((ms - end) / 300))
          buffer[out + 6] = full[i + 6] * (0.35 + 0.65 * smooth((age + 100) / 400))
          buffer[out + 7] = Math.min(full[i + 7], -tip)
          out += 8
        }
      }
      for (let n = 0; n < size; n++) {
        const age = ms - birth[n]
        if (age < 0) continue
        const i = nodeOffset + n * 8
        buffer.set(full.subarray(i, i + 8), out)
        // Expand a bud, overshoot slightly and settle to its true radius.
        buffer[out + 6] *= 0.12 + 1.16 * smooth(age / 370) - 0.28 * smooth((age - 370) / 230)
        out += 8
      }
      return buffer.subarray(0, out)
    },
  }
}

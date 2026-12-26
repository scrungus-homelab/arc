import { growth } from './growth'
import { expect, it } from 'vitest'
import { Camera, geometry, unchanged } from './geometry'
import type { Layout } from '../layout'

function graph(): Layout {
  return {
    nodes: [17, 32, 71, 90, 110].map((id, i) => ({
      id,
      x: i - 2,
      y: 1 - i,
      z: i / 2,
      active: i === 1,
      degree: i ? 1 : 4,
      kind: 'finding',
      status: 'open',
    })),
    edges: [32, 71, 90, 110].map((target) => ({ source: 17, target, relation: 'derived_from' })),
  }
}

it('keeps endpoint IDs, marker precedence and direction at every LOD', () => {
  const g = graph()
  for (const count of [4, 151, 1501, 6001]) {
    const edges = Array.from({ length: count }, (_, i) => g.edges[i % 4])
    const data = geometry({ ...g, edges })
    const stride = (data.length - g.nodes.length * 8) / count
    for (let j = 0; j < 4; j++) {
      const end = g.nodes[j + 1]
      expect(Array.from(data.slice(j * stride, j * stride + 3))).toEqual([-2, 1, 0])
      expect(Array.from(data.slice((j + 1) * stride - 5, (j + 1) * stride - 2))).toEqual([
        end.x,
        end.y,
        end.z,
      ])
    }
    expect([0, 1, 2, 3, 4].map((i) => data[stride * count + i * 8 + 7])).toEqual([2, 3, 1, 1, 1])
  }
})
it('detects coordinate, activity and relationship changes without relying on identity', () => {
  const g = graph(),
    next = graph()
  expect(unchanged(g, next)).toBe(true)
  next.nodes[0].active = true
  expect(unchanged(g, next)).toBe(false)
  next.nodes[0].active = false
  next.nodes[1].z = 1
  expect(unchanged(g, next)).toBe(false)
  next.nodes[1].z = 0.5
  next.edges[0].relation = 'tests'
  expect(unchanged(g, next)).toBe(false)
})
it('fits the first branch after a singleton without losing the camera angle', () => {
  const g = graph(),
    camera = new Camera()
  camera.yaw = 0.5
  camera.frame({ nodes: [g.nodes[0]], edges: [] }, 600, 400, 0)
  camera.frame(g, 600, 400, 0.04)
  for (const n of g.nodes) {
    const project = (axis: Float32Array) => axis[0] * n.x + axis[1] * n.y + axis[2] * n.z + axis[3]
    expect(project(camera.right)).toBeGreaterThan(0)
    expect(project(camera.right)).toBeLessThan(600)
    expect(project(camera.up)).toBeGreaterThan(0)
    expect(project(camera.up)).toBeLessThan(400)
  }
  expect(camera.yaw).toBe(0.5)
})

it('anchors every filament at the original endpoints without introducing extra nodes', () => {
  const g = graph()
  const edge = g.edges[0]
  const data = geometry({ ...g, edges: [edge] })
  const stride = 24 * 8
  const count = data.length - g.nodes.length * 8
  expect(count).toBe(5 * stride)
  for (let i = 0; i < count; i += stride) {
    expect(Array.from(data.slice(i, i + 3))).toEqual([-2, 1, 0])
    expect(Array.from(data.slice(i + stride - 5, i + stride - 2))).toEqual([-1, 0, 0.5])
    for (let j = i; j < i + stride; j += 8) expect(data[j + 7]).toBeLessThanOrEqual(0)
  }
  expect(geometry({ ...g, edges: [{ ...edge, relation: 'tests' }] }).length).toBe(
    stride + 8 * g.nodes.length,
  )
})
it('keeps vertical and self-linked geometry finite', () => {
  const g = graph()
  g.nodes[1].x = g.nodes[0].x
  g.nodes[1].y = g.nodes[0].y
  g.edges.push({ source: 17, target: 17, relation: 'refines' })
  expect(geometry(g).every(Number.isFinite)).toBe(true)
})

it('lights only the shaft near an active endpoint', () => {
  const g = graph()
  const single = { ...g, edges: [g.edges[0]] }
  const lit = geometry(single)
  expect(lit[7]).toBe(0)
  expect(lit[23 * 8 + 7]).toBe(-1)
  g.nodes[1].active = false
  const idle = geometry(single)
  expect(idle.filter((x, i) => i % 8 === 7 && x < 0)).toHaveLength(0)
})

it('extends a curved shoot from the old node even for a backwards link', () => {
  const { nodes } = graph()
  for (const [source, target] of [
    [17, 32],
    [32, 17],
  ]) {
    const layout = { nodes: nodes.slice(0, 2), edges: [{ source, target, relation: 'tests' }] }
    const replay = growth(layout)
    const seed = replay.at(0)
    expect(seed.length).toBe(8)
    const radius = seed[6]
    expect(replay.at(250)[6]).toBeGreaterThan(radius)
    const shoot = replay.at(825)
    expect(shoot.length).toBe(13 * 8)
    expect(Array.from(shoot.slice(0, 3))).toEqual([-2, 1, 0])
    const x = shoot[11 * 8 + 3]
    expect(x).toBeGreaterThan(-2)
    expect(x).toBeLessThan(-1)
    expect(shoot[11 * 8 + 7]).toBeLessThan(0)
    expect(replay.count(825)).toBe(1)
    expect(replay.at(826)[12 * 8 + 3]).not.toBe(x)
    expect(replay.at(replay.duration)).toEqual(geometry(layout))
  }
})

it('sprouts separate seeds without inventing a connection', () => {
  const replay = growth({ nodes: graph().nodes.slice(0, 2), edges: [] })
  expect(replay.at(450)).toHaveLength(16)
  expect(replay.at(450)[14]).toBeLessThan(replay.at(900)[14])
})

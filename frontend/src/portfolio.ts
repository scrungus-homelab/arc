import type { ResearchRecord } from './types'
export type Ref = Pick<ResearchRecord, 'id' | 'title'> &
  Partial<ResearchRecord> & { metadata?: { stale?: boolean } }
export type Track = Ref & {
  status: string
  goal?: number
  goal_title?: string
  priority?: number
  reason?: string
  assignment?: string
  outcome?: Ref
  blocked_by?: number[]
  awaiting_grade?: boolean
  cancellation?: string
}
export type Edge = { source: number; target: number; relation: string }
export type Snapshot = {
  frontier: Track[]
  frontier_next?: number | null
  nodes: Ref[]
  next?: number | null
  edges: Edge[]
  awaiting_assessment?: Ref[]
  week?: { day: string; evaluations: number; accepted: number; tokens: number }[]
}
export const stages = ['Queued', 'Active', 'Evaluation', 'Review', 'Completed', 'Blocked', 'Other']
export function phase(t: Track, pending: Set<number>) {
  if (t.status === 'completed' && t.outcome && pending.has(t.outcome.id)) return 3
  if (t.status === 'completed') return 4
  if (t.blocked_by?.length || t.status === 'blocked') return 5
  if (t.awaiting_grade) return 2
  return t.status === 'active' ? 1 : t.status === 'queued' ? 0 : 6
}
export function unique<T extends { id: number }>(items: T[]) {
  return [...new Map(items.map((i) => [i.id, i])).values()]
}
export function links(edges: Edge[], id: number) {
  return edges
    .filter((e) => e.source === id || e.target === id)
    .map((e) => ({ ...e, other: e.source === id ? e.target : e.source }))
}
export function caution(edges: Edge[], r: Ref) {
  if (r.metadata?.stale) return 'Stale evaluation'
  const related = links(edges, r.id)
  if (
    r.status === 'superseded' ||
    related.some((e) => e.target === r.id && e.relation === 'supersedes')
  )
    return 'Superseded'
  if (related.some((e) => /contradict|reject|dispute/.test(e.relation)))
    return 'Check conflicting evidence'
  return ''
}

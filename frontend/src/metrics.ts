import type { Campaign } from './types'
const formatter = new Intl.NumberFormat('en-US')
export const fmt = (n?: number | null) => (n == null ? '—' : formatter.format(n))
export const utc = (date?: string) =>
  date && Number.isFinite(Date.parse(date))
    ? new Date(date).toISOString().replace('T', ' ').slice(0, 19)
    : '—'
export const finished = (c: Campaign) => c.activity === 'completed' || c.desired === 'stopped'
export const rehearsal = (c: Campaign) => c.mode === 'fixture' && finished(c)
export const status = (c: Campaign) => {
  if (c.recovery) return c.recovery.state
  if (c.execution_policy?.portable) {
    if (c.desired === 'stopped') return 'stopped'
    if (c.blockers.length || ['blocked', 'login_required'].includes(c.activity))
      return 'needs attention'
    if (['queued', 'retrying', 'draining', 'waiting'].includes(c.activity)) return 'waiting'
    return c.desired
  }
  return c.activity === 'completed'
    ? 'completed'
    : c.blockers.length
      ? 'blocked'
      : c.activity || c.desired
}
export function effectiveLimit(c: Pick<Campaign, 'budget' | 'ceiling'>) {
  return c.budget == null ? null : Math.min(c.ceiling ?? c.budget, c.budget)
}
export function usage(c: Campaign) {
  const limit = effectiveLimit(c)
  const ratio = limit && c.spent != null ? c.spent / limit : null
  const excess = limit != null && c.spent != null ? Math.max(0, c.spent - limit) : 0
  const warning = excess
    ? 'Exceeded +' + fmt(excess)
    : limit === 0
      ? 'Zero allowance'
      : ratio == null
        ? 'Unavailable'
        : ratio >= 1
          ? 'At limit'
          : ratio >= 0.9
            ? 'Near limit'
            : finished(c)
              ? 'Final usage'
              : 'Budget'
  const label =
    ratio == null
      ? ''
      : ratio > 1 && ratio < 1.001
        ? '>100%'
        : ratio < 1 && ratio > 0.999
          ? '<100%'
          : Number((ratio * 100).toFixed(1)) + '%'
  return {
    warning,
    label,
    limit,
    ratio,
    excess,
    segments: Math.min(10, Math.round((ratio ?? (excess ? 1 : 0)) * 10)),
  }
}

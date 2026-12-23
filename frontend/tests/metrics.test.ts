import { it, expect } from 'vitest'
import type { Campaign } from '../src/types'
import { usage, rehearsal, status } from '../src/metrics'
const campaign = {
  budget: 100,
  spent: 70,
  desired: 'running',
  activity: 'running',
  blockers: [],
} as unknown as Campaign
it('shows exact usage and applies the reviewed ceiling', () => {
  expect(usage(campaign)).toMatchObject({ segments: 7, label: '70%', warning: 'Budget' })
  expect(usage({ ...campaign, ceiling: 50 })).toMatchObject({
    excess: 20,
    limit: 50,
    label: '140%',
    segments: 10,
  })
  expect(usage({ ...campaign, spent: 99 }).warning).toBe('Near limit')
  expect(usage({ ...campaign, spent: 100 }).warning).toBe('At limit')
  expect(usage({ ...campaign, spent: 1000001, budget: 1000000 }).label).toBe('>100%')
})
it('keeps missing and zero allowances distinct', () => {
  expect(usage({ ...campaign, budget: 0, spent: 0 })).toMatchObject({
    warning: 'Zero allowance',
    label: '',
    segments: 0,
  })
  expect(usage({ ...campaign, ceiling: 0 })).toMatchObject({ excess: 70, label: '' })
  expect(usage({ ...campaign, budget: null } as unknown as Campaign)).toMatchObject({
    warning: 'Unavailable',
    limit: null,
  })
})
it('keeps completion, accounting exceptions and execution state independent', () => {
  const c = {
    ...campaign,
    mode: 'fixture',
    activity: 'completed',
    desired: 'stopped',
    spent: 120,
    unknowns: 2,
    waived_unknowns: 1,
    blockers: ['allowance'],
  }
  expect(usage(c)).toMatchObject({ excess: 20, label: '120%' })
  expect(status(c)).toBe('completed')
  expect(rehearsal(c)).toBe(true)
  expect(rehearsal({ ...c, mode: 'subscription' })).toBe(false)
  expect(status({ ...campaign, desired: 'paused', activity: 'draining' })).toBe('draining')
})

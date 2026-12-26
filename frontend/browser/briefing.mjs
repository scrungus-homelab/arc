// Synthetic dashboard contract for both browser engines. No remote dependencies.
import { serve } from './fixture.mjs'

export async function scenario() {
  const fixture = await serve()
  const { state } = fixture
  const now = '2026-12-26T11:26:00Z'
  const record = (id, kind, title, author, body, details) => ({
    id,
    kind,
    title,
    author,
    body,
    details,
    created: now,
    status: 'recorded',
  })
  const results = [
    record(15, 'acceptance', 'Accepted research revision', 'controller'),
    record(14, 'evaluation', 'All three independent runs passed', 'evaluator'),
    record(13, 'finding', '10,000 queries matched the baseline', 'worker'),
  ]
  const mastermind = record(
    17,
    'briefing',
    'Search latency fell 22%',
    'mastermind',
    'The accepted change brought p95 from 12.1 ms to 9.4 ms. All three runs beat the target.',
    {
      sources: [14, 15],
      next_step: 'Review the accepted change. We reached the target, so I stopped further runs.',
    },
  )
  const analist = record(
    16,
    'briefing',
    'The gain holds on this test set',
    'analist',
    'All three runs used a warm index.',
    {
      sources: [14],
      next_step: 'Repeat after a restart.',
      concern: 'Cold caches remain untested.',
    },
  )
  const recent = [mastermind, analist, ...results]
  const campaign = state.api.campaigns[0]
  Object.assign(campaign, {
    activity: 'completed',
    approved: null,
    desired: 'paused',
    eligible: true,
    config: {
      ...campaign.config,
      objective: 'Bring p95 search latency below 10 ms with identical results.',
    },
    briefing: { mastermind, analist, results, recent },
  })
  state.research = (q) =>
    q.get('tool')
      ? { items: [] }
      : {
          usage: { tokens: 720000, budget: 1000000 },
          nodes: recent,
          edges: [{ source: 17, target: 14, relation: 'cites' }],
          frontier: [
            {
              id: 5,
              title: 'Remove repeated lookups',
              status: 'completed',
              priority: 0,
              body: 'Look for redundant work.',
            },
          ],
          awaiting_assessment: [results[1]],
        }
  const messages = [
    {
      body: 'Why do you recommend stopping?',
      request: 'id',
      kind: 'question',
      created: now,
      state: 'answered',
      answer: 'We met the 10 ms target. The next useful test would be a larger dataset.',
      sources: [{ node: 14, title: 'Independent evaluation' }],
    },
  ]
  const calls = []
  state.chat = (data) => {
    calls.push(data)
    if (data.verb === 'send')
      messages.push({
        ...data,
        state: 'failed',
        failure: 'startup',
        answer: 'The Codex process could not start.',
        created: now,
      })
    return {
      messages,
      objective: campaign.config.objective,
      evaluator_configured: true,
      thread: 'thread',
      spent: 8500,
      remaining: 579200,
      status: 'completed',
    }
  }
  return { ...fixture, campaign, messages, calls }
}

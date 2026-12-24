import { layoutGraph, type Graph, type Layout } from './layout'

type Request = { campaign: string; sequence: number; graph: Graph }
type Response = { campaign: string; sequence: number; layout: Layout }

// Keep only the current campaign. Coalesce queued snapshots before starting
// another traversal. Consumers must also check the sequence on in-flight replies.
let last: Response | undefined
let pending: Request | undefined

self.onmessage = ({ data }: MessageEvent<Request>) => {
  const latest = pending ?? last
  if (latest?.campaign === data.campaign && latest.sequence >= data.sequence) return
  if (!pending) setTimeout(flush, 0)
  pending = data
}

function flush() {
  if (!pending) return
  const { campaign, sequence, graph } = pending
  pending = undefined
  const layout = layoutGraph(graph, last?.campaign === campaign ? last.layout : undefined)
  last = { campaign, sequence, layout }
  self.postMessage(last)
}

# What the canary trace can tell us

27 December 2026 · [Pair 31 investigation](post-canary.md) · [Operator guide](https://github.com/scrungus-homelab/arc/blob/984a204/docs/research-usage.md)

## Four settled turns

[Run the audit](canary_audit.py) with the private canary directory as the argument and the revised ARC checkout on `PYTHONPATH`. The four terminal receipts reconcile to 711,375 raw tokens and 266.185 seconds summed wall time. The table assigns each usage interval once, prioritising command activity when several event kinds overlap. Durations end at the last usage notification in each turn and exclude 2.906 seconds outside those boundaries.

| Observed within interval | Raw tokens | Elapsed seconds |
|---|---:|---:|
| Shell open or command event, including mixed intervals | 222,434 | 131.982 |
| Only agent messages | 103,651 | 29.639 |
| Other recorded activity | 183,414 | 55.569 |
| No recorded activity | 201,876 | 46.089 |
| Total | 711,375 | 263.279 |

The B worker had a command open for 68.386 of 135.771 seconds. The output excerpts include file inspection, tests and timed comparisons of implementations. A command can overlap model activity. A long command does not, by itself, spend tokens. The primary planner traces recorded 21.198 seconds after B's successful assignment boundary and 12.021 seconds after C's, including the final replies.

**Purpose is less certain.** The existing category rules placed 484,051 tokens in unclassified intervals, 76,446 in mixed, 83,382 in coordination, 51,478 in strategy and 16,018 in administration. These rules cannot isolate the research inside a mixed interval or the intent of a shell command. Counting the administration label alone would miss framework work. Calling unclassified time waste would also be wrong.

The local guard read every usage notification before filtering and wrote only the invocation name and cumulative total. The seven unmatched readings peaked at 80,659. The interrupted C worker reached 165,848 without a terminal receipt. Neither observation belongs in the table. The historical logs cannot establish the ownership of the interleaved sequence.

## Revised candidate

- [Role guidance](https://github.com/scrungus-homelab/arc/commit/9a5691d) restores local file and test guidance, scopes remote reads, explains occupied slots and makes a committed assignment sufficient when no decision or required review remains. It preserves discretion over material uncertainty, further useful assignments, user direction, conflict checks, assessment and independent grading. The review tool now says at most once. The permission and settlement rules are unchanged.
- [Observations](https://github.com/scrungus-homelab/arc/commit/16744ef) separate the active receipt from anonymous other thread and turn pairs during a reply. Peaks are cumulative diagnostics with no authority to spend or settle. The operator report shows elapsed time and events at each usage boundary, failures, whole-turn time and controller call counts. Interleaving tests preserve the active receipt, cover duplicate updates, cap foreign streams and omit provider IDs. A complete primary trace says nothing about absent events from other sources.
- On deployed main `371d367`, the four synthetic opening prompts grew from 25,225 to 26,317 bytes after clarifying the instructions. [Four controller variants](context_replay.py) retained identical grade inputs and results. The conditional path used one planner call for B and two for C including the overlap check. All [three review paths](handoff_probe.py) reproduced the earlier result and [nine decision scenarios](delegation.py) passed. These are scripted decisions. No estimate of live savings follows.
- An isolated preview of `16744ef` passed helper checks, a loopback command and receipt test, readiness and three scheduler admission dry runs. The next commit only sorted report imports and added a documentation example. The earlier empty preview was retired. No paid turn ran. Profile pairing and synthetic Git access remain prerequisites for a real campaign.

## Proposed transcript for the next synthetic benchmark

**Keep a full observable transcript in the private benchmark evidence store.** The ordinary research launcher uses an ephemeral thread and temporary home. It retains selected evidence, final output and bounded diagnostics. Pod logs and the terminal receipt cannot reconstruct a conversation. The local canary had no Kubernetes pods.

1. Capture model-facing inputs and ordered event envelopes at the trusted App Server boundary, starting before the first turn and before filtering by thread. Include all observed threads, command text, working directory, tool calls and results, visible messages, edits, retries, compaction and final status. Record event sequence, monotonic time, role, operation, attempt, thread, turn and item references. Use opaque identifiers consistent across the run. Exclude authentication, private reasoning, environment secrets and credentials. Never dump raw stdio.
2. Record each usage notification with its last and cumulative counters. Correlate with controller request, response and later write settlement. Keep pending, committed, rejected and unknown outcomes distinct. Preserve the charge from the verified terminal receipt. Never sum cumulative peaks. Reconcile independent streams and investigate mismatches before another paid attempt.
3. Persist incrementally outside the pod so interruptions retain partial evidence. Use authenticated, access-restricted encrypted storage with short retention, explicit gap markers, byte bounds and a final completeness check. Exclude transcripts from prompts, public artefacts and normal cluster logs. Validate redaction, overlapping turns, retries, abrupt termination and dropped events using synthetic data before live capture. Do not weaken isolation or introduce a per-campaign runtime switch.
4. Compare both benchmark arms with the same observation policy. Classify actions from observed evidence and inspect ambiguous intervals manually. Preserve genuine verification and explicitly identify uncertainty. Even an exhaustive visible transcript cannot prove how many tokens a particular tool saved or reconstruct hidden reasoning.

This capture is proposed. The shipped diagnostic stores counts, timings and event kinds only. A full transcript requires a separate retention and access decision before use with private production campaigns.

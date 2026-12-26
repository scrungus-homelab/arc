# 0018 — Token efficiency and research outcomes

**Status** Proposed · **Date** 2026-12-26

Can ARC reach the same independently verified research outcome as an ordinary Codex CLI session using fewer total tokens? Measure where delegation, independent assessment and retained knowledge earn back their cost.

The [0017 live run](0017-end-to-end-cleanup.md#live-baseline-on-aede432) consumed 203,550 tokens before either worker started. The objective explicitly required two investigations and included a concurrent chat question. That run exposed planning overhead but provides no comparison against ordinary Codex. Keep the original receipts and lifecycle checks in 0017.

## Architectural review

| Area | What to measure and test |
| --- | --- |
| Orchestration | Track planning, delegation, reviews and wake-ups per verified result. Let the Mastermind choose the smallest useful set of investigations. Identify decisions that repeat without new evidence. |
| Context management | Measure repeated instructions, snapshots, history and tool results. Compare a compact current-state summary with on-demand retrieval. Distinguish empty sources from unavailable ones. |
| MCP | Measure advertised schema bytes, call counts, failed lookups and repeated reads after writes. Test on-demand discovery while preserving authorized direct access. Treat bytes as diagnostic data only. |
| Agent lifecycles | Compare cold starts, safe session reuse and parallel work. Track repeated setup, stale work and cancellation costs. Keep the analist independent and sessions isolated by identity and campaign. |
| Knowledge reuse | Repeat a related investigation with retained evidence available. Measure avoided experiments and the cost of capture, retrieval, review and revalidation. Check that stale or disputed claims cannot silently replace verification. |

The controller stays deterministic. Agents decide how to investigate. Preserve repository permissions, approval boundaries, independent grading, receipt reconciliation and full token accounting throughout.

## Matched comparison

1. Use a clean copy of the same fixture and identical human goal, model, effort, permitted commands, evaluator and stop condition. Give both arms the same starting information. Let each decide how to solve the task without prescribing workers. Start cold, alternate order and report warm follow-ups separately.
2. Compare a trivial control to isolate fixed overhead and a representative multi-step investigation with reusable evidence. Include failed runs and attempts to recover. Grade both with identical protected positive and negative controls. Stop on a pass or the authorized limit. Record runs with no pass separately.
3. Collect input (including its cached subset), output (including reasoning), elapsed time, first verified pass, attempted and duplicate work, and accepted outcomes. Sum turn deltas once across all roles. Separately report chat and a matched no-chat control. Keep approval and usage accounting unchanged. Require comparable quality and fewer total tokens to claim efficiency. Do not treat a smaller request, fewer calls, or a faster response alone as proof.
4. Require an explicit aggregate allowance and headroom for active turns before live comparison. Neither a direct CLI session nor a budget increase is authorized by this record.

## Interpreting the results

Report successful runs out of attempts, total tokens across all attempts per verified success, and time to first pass for each workload and arm. With zero successes, report the spend and mark the ratio undefined. Keep the trivial control separate from the research workload. For follow-ups, give both arms access to their own prior work and include the initial investment in the cumulative comparison.

Record model and runtime versions, settings, fixture and evaluator revisions, and sanitized receipt totals. Change one architectural factor at a time. Report negative results and uncertainty. The live benchmark requires separate authorization.

## Decisions before live trials

- Which representative research task and follow-up should be used, and what quality criteria must both satisfy?
- How many paired runs and what aggregate allowance are appropriate?
- Should measured efficiency become a release criterion, and what regression tolerance should apply?

## Completion

Publish a reproducible comparison with limitations, identify which changes improved verified outcomes per token, and record a decision on the release criterion. Keep operational verification in [0017](0017-end-to-end-cleanup.md).

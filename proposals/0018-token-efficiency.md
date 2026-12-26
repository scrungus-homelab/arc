# 0018 — Token efficiency and research outcomes

**Status** Baseline measured · architecture decision pending · **Date** 2026-12-26

How much independently verified research progress does ARC deliver per percentage point of subscription allowance compared with an ordinary Codex CLI session? Compare both the cost of reaching the same quality and the quality reached at the same cost. Measure where delegation, independent assessment and retained knowledge earn back their cost.

The [0017 live run](0017-end-to-end-cleanup.md#live-baseline-on-aede432) consumed 203,550 tokens before either worker started. The objective explicitly required two investigations and included a concurrent chat question. That run exposed planning overhead but provides no comparison against ordinary Codex. Keep the original receipts and lifecycle checks in 0017.

## Architectural review

| Area | What to measure and test |
| --- | --- |
| Orchestration | Track planning, delegation, reviews and wake-ups per verified result. Let the Mastermind choose the smallest useful set of investigations. Identify decisions that repeat without new evidence. |
| Context management | Measure repeated instructions, snapshots, history and tool results. Compare a compact current-state summary with on-demand retrieval. Distinguish empty sources from unavailable ones. |
| MCP | Measure advertised schema bytes, call counts, failed lookups and repeated reads after writes. Test on-demand discovery while preserving authorized direct access. Treat bytes as diagnostic data only. |
| Agent lifecycles | Compare cold starts, safe session reuse and parallel work. Track repeated setup, stale work and cancellation costs. Keep the analist independent and sessions isolated by identity and campaign. |
| Knowledge reuse | Repeat a related investigation with retained evidence available. Measure avoided experiments and the cost of capture, retrieval, review and revalidation. Check that stale or disputed claims cannot silently replace verification. |

Scale coordination to the task. Test whether the Mastermind can handle a straightforward fix directly under the same edit and grading constraints. Any change to its write authority requires separate review. Avoid mandatory delegation and repeated planning when they add no evidence. The controller stays deterministic. Agents decide how to investigate. Preserve repository permissions, approval boundaries, independent grading, receipt reconciliation and full token accounting throughout.

## Benchmark repository

Build a dedicated synthetic Python key-value lookup library inspired by [ARC’s lookup@1 workload](https://github.com/scrungus-homelab/arc/blob/aede432356bff2f3fd9cb9a9317710c83739608b/website/experiments.mdx). Include realistic source, documentation, public tests and development datasets. Keep the evaluator, hidden data and acceptance criteria outside the editable tree. Verify known passing and failing controls before trials. A and B start independently. C continues each arm’s own verified B solution.

### A — Fix a correctness defect

> The lookup engine occasionally returns incorrect results when multiple records share the same key. Identify and fix the defect without changing the public API or introducing dependencies.

Seed a boundary defect in the sorted lookup implementation. Specify duplicate-key semantics in the public API contract. Require all existing tests and 10,000 generated hidden cases to pass, including duplicates at both ends, empty inputs and misses. Reject changes to the evaluator, API or dependencies and slowdowns above 5% against the starting implementation on the performance suite. This measures fixed overhead on a task suited to one session.

### B — Research lookup throughput

> Maximise lookup throughput across the supplied workloads while preserving exact results and keeping peak memory consumption below 256 MiB.

Start with a correct but inefficient implementation over one million records. Exercise hits, misses, repeated queries and skewed key frequencies. Include index construction in elapsed time. Design the workload so hashing, binary search, memoisation, batching, compact representations and hybrid approaches have meaningful trade-offs. Keep the choice of method with the agent.

Require exact answers on every hidden dataset, peak memory below 256 MiB, at least 30% higher aggregate throughput than the reference and no individual workload more than 10% slower. Calibrate the target before trials. Record the best verified throughput at common budget checkpoints, including improvements beyond the minimum pass.

### C — Adapt to a changed workload

> The lookup engine now needs to support frequent insertions and deletions alongside queries. Optimise mixed-workload throughput while retaining the performance improvements achieved for read-only workloads.

| Workload | Reads | Inserts | Deletes |
| --- | ---: | ---: | ---: |
| Read-heavy | 95% | 4% | 1% |
| Balanced | 60% | 25% | 15% |
| Write-heavy | 30% | 40% | 30% |

Check exact results throughout generated mutation sequences against a correct mixed-workload reference. Require at least 30% higher aggregate mixed throughput than that reference, at least 90% of the arm’s verified B read-only throughput and peak memory below 256 MiB. Report absolute read-only throughput too, since the two B solutions may differ.

ARC retains its campaign, exploration graph, knowledge, experiments and accepted implementation. Codex retains its original session, working directory and research artifacts. Count the cost of producing and curating the evidence in B when reporting B+C. If B fails, record C as blocked and the sequence as unsuccessful. Never silently substitute the other arm’s solution.

## Matched trials

- One pair means one ARC run and one standalone Codex CLI run. Match the human objective, starting revision, model, reasoning effort, speed, hardware, permitted commands, evaluator and stopping rules. Give both the same initial information. Let each choose its strategy, worker count and experiments.
- Start A and B cold. Alternate which arm runs first and pair the hidden seeds. Preserve the warm B-to-C transition. Pin the scoring formula, repetitions, measurement noise policy and positive and negative controls before collecting results.
- For A, stop at the first verified pass or limit. For B and C, record time and spend to first pass, then allow both arms to improve within equal predeclared limits. Score only candidates verified by each checkpoint. Compare at equal raw-token budgets and equal weighted usage where possible.
- Include failed attempts, retries, duplicate work, abandoned hypotheses and recovery. Keep chat out of the primary comparison. If testing chat, use a matched no-chat control and report incremental cost and delay separately within the approved stage.
- Record model and runtime versions, configuration, fixture and evaluator revisions, seeds and sanitised receipt totals. Change one architectural factor at a time. Keep raw sessions, account details and credentials private.

### Original planning estimates

| Stage | Paired trials | Raw tokens across both arms |
| --- | --- | ---: |
| Overhead check | One A pair | 200,000 |
| Research pilot | One B → C pair of sequences | 1,000,000 |
| Full comparison | Five A pairs and five B → C pairs of sequences | 6,000,000 |
| **Maximum across stages** | | **7,200,000** |

The operator subsequently authorised up to 10,000,000 subscription tokens for the entire effort, including both arms, setup, failures and repeats. Keep the prior 0017 run separate. Review results before expanding each stage. If A exhausts its allowance without a verified result, investigate before proceeding. Reserve headroom for in-flight turns that can exceed estimates. Stop admissions when the remaining allowance cannot safely support another turn. This approval does not cover paid API use, buying credits, production releases or increasing the separate 0017 allowance.

## Measuring efficiency

The primary outcome is verified progress per percentage point of weekly subscription allowance. Report the cost of reaching the quality threshold and the best verified quality at comparable spend. A faster response, fewer tool calls or fewer raw tokens alone cannot establish better subscription efficiency.

| Measure | Calculation and interpretation |
| --- | --- |
| Raw tokens | Sum receipt deltas once across every role and attempt. Add input and output. Cached input is part of input and reasoning is part of output. Break down by role, phase and chat. |
| Weighted usage | Apply the model and speed specific rates to uncached input, cached input and output separately. Sum across turns. Record the rate card and date used. This is a proxy for relative cost. |
| Weekly allowance | Sample the same subscription bucket immediately before and after each arm. Record percentage-point changes only within one reset window. Isolate other activity where possible. Flag concurrent usage, missing samples, resets and rounding. A flat rounded reading cannot establish zero cost. |

For example, the [OpenAI rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) reviewed on 2026-12-26 lists standard GPT-6.3 Astra rates of 200, 10 and 1,000 credits per million uncached input, cached input and output tokens respectively. The relative weights are 20, 1 and 100. Recheck rates before trials. Keep the existing raw-token ledger and approval controls unchanged.

For planning on [Pro 200](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers), the full 7.2M-token ceiling was estimated at roughly 0.2% of a week for heavily cached sessions, 0.7% at the 0017 test mix and 1–2% as a planning allowance for less cache-efficient research. These scenarios extrapolate observed usage using relative credit weights. They are neither a published conversion nor a guaranteed upper bound. The 0017 input was about 82.6% cached and lacked a before-reading. Its actual weekly cost is unknown. Recalibrate with paired readings during the pilot. If percentage changes are too small to resolve, aggregate clean samples and report weighted usage separately, leaving actual cost unresolved.

For each arm and workload report successes over attempts, total spend including failures per verified success, elapsed time, time to first pass, best verified performance, duplicate experiments and evidence reused versus rediscovered. Report raw tokens, weighted usage and attributable allowance side by side. With zero successes, report spend and mark cost per success undefined. Show C separately and B+C cumulatively.

## Proposed release policy

Establish a repeatable baseline before enforcing a live gate. The initial targets below compare raw tokens per verified success at comparable quality against standalone Codex. Also report weighted and measured subscription outcomes. Investigate disagreements before claiming an efficiency gain.

| Workload | ARC target relative to Codex |
| --- | ---: |
| A — fixed overhead | At most 2× |
| B — research | At least 20% fewer tokens |
| C — follow-up | At least 40% fewer tokens |
| B+C — cumulative | At least 25% fewer tokens |

Separately compare cost per verified success against the previous validated ARC release under matched conditions. Use attributable allowance where the measurement resolves the difference. Predeclare the weighted proxy for trials where it cannot. Report uncertainty and repeat noisy or borderline comparisons. Five pairs are an initial sample.

| Regression | Proposed action once calibrated |
| --- | --- |
| Under 5% | Accept if quality holds |
| 5–10% inclusive | Investigate |
| Over 10% | Block release if confirmed by repeat trials |
| Lower correctness or success rate | Block pending investigation regardless of cost |

Run deterministic checks for prompt size, redundant calls and receipt accounting in CI. Reserve live comparisons for material changes to orchestration, prompts, MCP, scheduling or models. Review the pilot evidence and explicitly decide whether to activate the release gate.

## Completion

Deliver a reproducible comparison with limitations, identify which architectural changes improved verified outcomes per unit of usage, and record the release decision. Keep operational verification and the original canary evidence in [0017](0017-end-to-end-cleanup.md).

## Trial protocol and deviations

The original 200,000-token A estimate proved too low. The pilot used 2,030,429 tokens across all three workloads including two standalone setup attempts. Both setup attempts recovered from tooling issues and passed, but were excluded from the paired comparison. The local sandbox needed the Codex helper binaries and dedicated writable scratch space. Count every attempt against the authorised ceiling.

The repeat series uses ARC controller revision 570fe7f against standalone Codex CLI 0.180.0, GPT-6.3 Astra at medium effort. Keep the model and tools fixed for the series. The plan specified five paired seeds, alternating order. Stop after four complete pairs at the operator’s request and keep any unpaired costs separate. Use a fresh workspace for A and B. C starts only after a verified B result. Both arms retain their own session or campaign. The controller runs against disposable PostgreSQL and Git with a local transport for real model calls and MCP. Evaluate on an isolated Linux CPU. This is separate from 0017 fleet and session-lifecycle testing.

The first submission is the common stopping point for this series. Compare pass rates, spend per success and verified performance. This isolates coordination cost without giving either system extra rounds of grader feedback. Additional optimisation beyond a pass at fixed spending checkpoints remains a separate experiment. Keep the baseline and setup runs distinct from the repeated trials.

## Four-pair baseline

The 0018 implementation branch contains the protocol, measurements and analysis in `runner/efficiency/RESULTS.md`. Both systems passed all twelve primary submissions. ARC spent 2.19× as many raw tokens on A, 1.97× on B and 3.03× on C. Combined B+C averaged 565,568 tokens for ARC and 227,338 for Codex. The four paired ratios ranged from 1.79× to 3.61×. The aggregate weighted ratio was 2.91×. None of the cost targets held.

ARC produced faster implementations in most comparisons. Pair 12’s advantage shrank substantially on sparse keys. Standalone reached all four B+C passes below 300,000 tokens per sequence. ARC reached none at that retrospective checkpoint. The four-pair stopping decision and single synthetic repository limit generalisation. This measures first submissions, leaving best quality at matched post-pass spending unresolved.

Keep the release gate advisory. Planning accounted for 28% of ARC B+C tokens. Workers alone spent 1.80× standalone, and follow-up workers received no curated knowledge claims. Test safe worker continuation first with fresh authorization and verified inputs. Compare it with fresh workers before changing other factors. Review a one-turn implementation path separately, preserving approval boundaries and external grading. No expansion of Mastermind authority was approved. Keep the live part of 0017 on hold pending the architecture decision.

The series stopped at 6,684,157 subscription tokens, including 4,429,700 matched, 2,030,429 setup and pilot, and 224,028 for an unpaired fifth ARC A already in flight. The shared weekly meter moved from 11% to 13% used. Actual benchmark attribution remains unresolved.

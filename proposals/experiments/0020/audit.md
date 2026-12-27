# 0020 · Implementation review before the live benchmark

27 December 2026 · [Proposal](../../0020-model-facing-workflow.md) · [Changes from main](https://github.com/scrungus-homelab/arc/compare/e1c5bf9...79bd46c) · [Candidate](https://github.com/scrungus-homelab/arc/tree/79bd46c8f2b45942726c0eb385d7edba08fac17f)

**Paused before live validation.** The feature branch includes main through `e1c5bf9`. No deployment, campaign, paid comparison or merge into main took place. The historical first-submission results remain the baseline. This review used temporary databases, synthetic repositories, local app-server processes and a scripted provider.

## What the models now have to do

For an ordinary bounded assignment the Mastermind can issue one investigation and close with a short decision. The worker can return the edit and one report. ARC still validates authority, accounts for usage and sends a candidate for independent grading. The Mastermind can investigate before assigning when the answer would affect priority, feasibility, scope or the decision to proceed. Conflicting evidence, missing information, required reviews and deliberate replication still warrant work.

| Recommendation | Decision and implementation | Evidence and remaining uncertainty |
|---|---|---|
| Account for work created by ARC | [Record usage boundaries and admission reasons](decisions.md#measurement) outside the prompt. Link same-operation worker handoffs to their pinned assignment. Flag repeated record reads and distinguish independent reviews and repeats. | The historical worker had 22 unlabelled intermediate steps. A loopback command crossed two usage updates. Recovery and malformed or missing telemetry tests preserved the charging path. Only observed actions can be classified. No shell intent or polling guesses. |
| Delegate without solving twice | [Restore outcome-first delegation](decisions.md#delegation). Share relevant evidence, constraints and risks. Workers choose diagnosis, implementation and verification. Retain requested and registered protocols. | [All eight historical planners](../../0020-model-facing-workflow.md#delegation-investigation--27-december-2026) opened the same fixture as the worker. A scripted bounded task needed one assignment write. Contradictory evidence still led to reads and independent review. Actual duplication needs live assessment. |
| Remove recurring administrative reads | [Supply current capacity, own slot, active assignments, review and overlap coverage](decisions.md#administration). Keep scoped reads for incomplete, stale or conflicting information. Use visible actions directly and check their dispositions. | Both main and the candidate supported paths with 10, 3, 2 and 9 planner calls. Three includes the relevant overlap check. This shows the shorter path is feasible. The script chose the actions, so a 70% behavioural saving remains unproven. |
| Capture reports and status once | Use final worker text and the existing graph links. Preserve the explicit blocker, citation, challenge and independent assessment paths. [Separate current decisions and reviews from older briefings](https://github.com/scrungus-homelab/arc/commit/0f44465). | An ordinary worker needed no ARC write. A blocker still generated an escalation. The old view could put an outdated stop recommendation first. Browser checks covered the corrected ordering. Budget, status and grades remain available through existing operator views. |
| Remove planner turns that buy no decision | [Coalesce the sole already-authorised repeat](https://github.com/scrungus-homelab/arc/commit/eb5f29e) in the uncontested one-slot case and recheck at dispatch. Keep ordinary group waits and admission controls. | The isolated path fell from five turns to four. Intervention at selection or dispatch, competing evidence and uncertainty return control to the Mastermind. No general skip rule. |
| Reduce repeated context | [Render verified references and conditional procedures](context.md). Keep stable guidance first, the actual assignment, negative results, source IDs, independent concerns and stale markers. [Compact campaign names, job IDs and evidence digests](https://github.com/scrungus-homelab/arc/commit/d833813) only on a copy. | The old assignment also appeared as a 1,200-character excerpt. Collision and revision tests preserve distinct evidence. Full digests remain available by node ID. The latest comparison below includes the extra handoff data. |
| Carry evidence across fresh jobs | [Link the accepted base to its grade, implementation, worker report, goal and original approval](https://github.com/scrungus-homelab/arc/commit/5761696). Include the latest non-stale failed grade on this base under the current approval. Preserve contrary claims, review concerns and paged reads. | A grade buried under 30 records was still identifiable. A changed base, stale record or foreign campaign could not supply the accepted link. Prior work is historical. The model receives permitted verdicts and references only. Private evaluator bodies, hidden metrics and transcripts stay out. |
| Reuse development methods without reusing scores | Pin the validated method catalogue once the workspace is known. Show family, size or check path and test, CPU ceiling where specified, and the last compatible diagnostic's implementation, result ID and status. Keep required checks and encourage existing tests. | The diagnostic lookup requires the same campaign, validated method, approval, base and active goal revision. Changing the scope removed the result. Suspension removed the method. [Fresh receipt tests](https://github.com/scrungus-homelab/arc/commit/3fe2fba) rejected old receipts even when a new candidate had the same outcome. CPU ceilings are limits, not measured costs. |
| Preserve useful research | Leave depth and additional checks to the worker. Require evidence and limitations once. | [A 22-step and an eight-step worker both handled sustained growth](worker.md). [Two synthetic designs](continuity.md) passed the supplied and smoke tests, but only one survived the retained-input stress case. No arbitrary step cap, compulsory benchmark or automatic retry. |

## Alternatives left out

- **Direct dispatch from an operator suggestion** would create a second source of execution authority. Existing suggestions cannot replace the authenticated parent workspace and approval chain. [Separate design review](../../0020-model-facing-workflow.md#can-a-worker-start-without-a-mastermind-turn) remains appropriate. Chat permissions and spending stay unchanged.
- **Persistent or forked workers and cache-key overrides** lack a demonstrated end-to-end benefit. [CLI 0.180.0 ignored the supplied start and resume keys](../../0018-token-efficiency.md#protocol-results-on-codex-cli-01800). Sharing a key does not establish a hit. Resuming replayed old tool content. Losing the usage baseline across processes double-counted the earlier turn in the fixture. Fresh production jobs avoid that risk. Recheck behaviour on the benchmark CLI.
- **Compulsory discovery, a checkpoint store, bundled settlement and a replacement planner protocol** stay out. The [0018 comparison](../../0018-token-efficiency.md#decision-after-the-integrated-benchmark) regressed as a bundle. It did not isolate each cause. The [catalogue control](continuity.md) saved just 12 opening bytes without the launcher on this CLI. Real discovery calls still need measurement.
- **Automatic execution of recovered artifacts or access to protected results** would change trust boundaries. Existing public checks, validated methods, source links and fresh measurements cover the safe cases. Missing evidence remains unknown. No general-purpose command registry or model-written administrative log was added.

## Combined offline comparison

These are summed UTF-8 bytes of ARC's rendered opening prompts. Every build ran the same scripted B and C workflow. The third build isolates the cost of adding evidence and risk guidance. The last includes the merge from main and final history compaction.

| Opening | Main e1c5bf9 | Previous candidate 3fe2fba | Evidence 5761696 | Combined 79bd46c |
|---|---:|---:|---:|---:|
| B Mastermind | 8,826 | 4,731 | 4,764 | 4,717 |
| B worker | 7,987 | 4,280 | 4,367 | 4,151 |
| C Mastermind | 13,523 | 9,384 | 9,635 | 8,958 |
| C worker | 12,440 | 7,939 | 8,244 | 7,399 |
| **Total** | **42,776** | **26,334** | **27,010** | **25,225** |

The additional evidence and guidance cost 676 bytes. The combined build saved 1,109 bytes against the previous candidate and 17,551 against main (41.0%). A separate bounded handoff fell from 13,680 to 8,681 bytes (36.5%). The role catalogues were byte-identical. Removing only the prompt byte counts from the four replay records left identical traces, graph counts and candidate files at simulated grading. These diagnostics exclude provider boilerplate, model choices, tool output and real grades.

The [continuity replay](continuity.md) passed all seven configurations on the first integration (`d833813`). Over six scripted provider inputs through repair the short fresh path used 311,797 canonical JSON bytes and resume used 334,905 (+7.4%). This is a different measure from the table. Cache savings, autonomous recovery and actual costs remain unknown.

## Verification and reproduction

Across the integration checks, 323 distinct targeted Python tests passed on macOS with disposable PostgreSQL. The first integration passed 320. Two subsequent upstream commits changed service shutdown, deployment settings, browser testing and chat rendering. They left the model workflow untouched. The final merge retained both tests added at the same location in the browser suite. It passed 32 targeted Python tests including three new shutdown tests, the four replays and the delegation scenarios. The first suite skipped the optional MCP SDK test. That test passed separately with the repository's pinned SDK installed for both the process and its child. The dashboard type check, build, 23 frontend tests, 23 browser checks including the Playwright review, public documentation audit, Mint validation and link check passed. This was a development rehearsal. Linux release and cluster validation remain separate.

Reuse the [socket and synthetic fixture setup](README.md#reproduction). From the proposal checkout, after fetching the feature branch, keep the original temporary directory, exports and cleanup trap. Use a separate subdirectory per revision.

```sh
for rev in e1c5bf9 3fe2fba 5761696 79bd46c; do
  out="$tmp/audit-$rev"
  mkdir -p "$out/render"
  git archive "$rev" | tar -x -C "$out"
  (
    cd "$out"
    export PYTHONPATH="$PWD:$PWD/tests:$tmp" REPLAY_RENDER="$out/render"
    if [ "$rev" = e1c5bf9 ]; then
      python3 "$lab/context_replay.py" > replay.jsonl
      python3 "$lab/delegation.py" > delegation.txt
    else
      python3 "$lab/context_replay.py" --projected > replay.jsonl
      python3 "$lab/delegation.py" --candidate > delegation.txt
    fi
    wc -c render/*.prompt
    if [ "$rev" = 79bd46c ]; then
      unset REPLAY_RENDER
      python3 "$lab/boundaries.py" --candidate
      python3 "$lab/continuity.py" > continuity.jsonl
    fi
  )
done
```

Compare the final JSON records exactly, the preceding records excluding only `prompt_bytes`, and each matching tool catalogue with `cmp`. Use the same scoped tests as the [controller and telemetry experiments](decisions.md) plus `test_model_context`, `test_goal_evidence`, `test_mounted` and the chat suites. Timestamps and tool output sizes can vary.

**Stop here until the operator authorises the live run.** At that time, integrate the latest main, verify the deployed candidate contains these changes, and record exact ARC and Codex versions and settings. Keep the original first-submission protocol separate from repairs, blind defect discovery, supplementary memory tests and the ambiguous mission. Measure spend and quality across the whole team. Never count the same cached input or reasoning tokens twice.

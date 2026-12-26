# 0017 — End-to-end campaign cleanup and verification

**Status** Accepted · **Date** 2026-12-26 · **Baseline** [ARC aede432](https://github.com/scrungus-homelab/arc/tree/aede432356bff2f3fd9cb9a9317710c83739608b)

Use one disposable regular-user workspace to verify how enrollment, research, chat, publication and upgrades interact. Keep the original decisions in the five linked proposals. Record remaining work and evidence here. The campaign standard in [0010](archive/0010-campaign-standards.md) and the fleet release model replace earlier opt-ins and independently selected production runtimes.

## Authority and human steps

- Obtain a dedicated test identity and approved private repository scope. The account holder completes identity and Codex sign-in, any interactive reauthentication and GitHub App consent or removal. Never request credentials in a report.
- Before live work, record the exact synthetic objective, CPU evaluator, repository, research ref, models, aggregate allowance and first-run authorization. Include chat and both comparison runs. Reserve headroom for usage above estimates. Stop if the remaining allowance cannot support the test.
- Limit publication to a synthetic change on the test research branch. Preserve default branch and owner state. Keep suspension, logout, revocation and rollback confined to the disposable identity. Use an isolated restored copy for disruptive failures. No authority here to modify another user's account, waive usage or trigger a production outage.
- Keep private identifiers, logs and receipts outside the proposal. Each check needs a release, observed result and evidence location. Record synthetic, live and unverified results separately.

## One scenario and closure checklist

Start with a small repository whose sample report has a wrong total. Pin a primary JSON check and a known bad control. Keep the checked file editable and the grader protected. Use independent investigation tasks to compare the same starting revision under one and two slots. Reset through separate disposable copies or fresh test branches, preserving existing evidence. Compare matched runs with and without chat.

| Source | Existing evidence | Still to demonstrate |
| --- | --- | --- |
| [0006](0006-multi-tenancy.md) | A disposable identity and workspace passed isolated upgrade, rollback and restoration. | Verify real regular-user login, renewal, logout and session isolation. Complete the separately approved personal campaign. |
| [0007](0007-self-service-provisioning.md) | Provisioning, routing, retention and the repository picker shipped. | Select only the authorized test repository, reject unrelated access, observe one graded publication to the research branch, revoke access and verify denial. |
| [0003](0003-concurrent-research.md) | Matched mounted tests covered duplicate prevention, cancellation, competing passes and stale publication. | Demonstrate overlap, renewal, recovery and independent settlement on the intended provider. Record time to first verified pass, queue delay, useful findings, duplicated work, stale results, charges and return to one slot. |
| [0009](0009-campaign-conversation.md) | Chat and research have separate delivery and receipt paths. | Ask about evidence during both busy slots. Verify the answer arrives during work, steering arrives once, and no research restarts. Compare latency, throughput and charges with the control. Exercise lost delivery and unconfirmed usage without replay. |
| [0014](0014-unified-campaign-runtime.md) | Fleet checks cover image convergence and paused upgrades. Migration 7 passed interruption, rollback and repeat application on a disposable database. | Exercise a populated workspace through suspension and return. Validate a release transition with approved work, drain before incompatible changes, require review after evaluator pin changes, and recover from failed promotion on an isolated stack. Compare balances, receipts, approvals and Git tips. |

## Recovery and exit

1. Capture a read-only baseline. Check existing unconfirmed usage against durable receipts. Settle proven outcomes once. Preserve unmatched holds and document the operator decision needed. Do not replay a provider request to reconstruct a receipt.
2. Rehearse expiry, missing delivery, stale writes and failed rollout with fixtures before live tests. Add regression coverage for each defect and rerun the affected path. Treat unavailable live evidence as pending.
3. Stop on unexpected spend, identity mismatch, uncertain publication or changed scope. Reconcile before retrying. Withdraw test access and verify the original workspace is unchanged.
4. Close each source proposal against its row, link evidence and archive it once verified. Close this effort when all rows have a recorded outcome and any deferred scope has an explicit decision. Framework improvement, replay and mission design remain independent.

## Efficiency and verification record

The primary comparison is total tokens to the same independently verified result against an ordinary Codex CLI session. Treat the deliberately forced two-worker workload as a coordination stress test. It cannot establish whether ARC is more efficient on research.

### Live baseline on aede432

A regular user signed in and selected the authorized empty repository. The synthetic objective required a single JSON file, a separate arithmetic report and primary evaluation. The Mastermind queued both investigations. A concurrent question about the gate and acceptance returned in 35.4 seconds during the same planning operation. The answer correctly reported no accepted result but lacked the configured comparison rule.

| Receipt | Uncached input | Cached input | Output | Total |
| --- | ---: | ---: | ---: | ---: |
| Planning | 23,242 | 122,412 | 1,321 | 146,975 |
| Chat | 11,889 | 44,476 | 210 | 56,575 |
| Combined | 35,131 | 166,888 | 1,531 | 203,550 |

The planner issued 20 MCP calls with 4,626 recorded response bytes. Four reads failed, three at the full-repository boundary for the empty revision and one for a missing file. The ledger settled both receipts without a hold. The campaign exceeded its initial 180,000 reservation budget by 23,550 and paused before a worker started. Zero grades and zero publications. There is no time to a verified pass. Evidence is in the isolated campaign's first arc_turn, arc_mcp_call, arc_message and arc_work records. Cached input is part of input. No per-tool token attribution is available.

### Matched comparison before further expansion

1. Use a clean copy of the same fixture and identical human goal, model, effort, permitted commands, evaluator and stop condition. Give both arms the same starting information. Let each decide how to solve the task without prescribing workers. Start cold, alternate order and report warm follow-ups separately.
2. Compare a trivial control to isolate fixed overhead and a representative multi-step investigation with reusable evidence. Include failed runs and attempts to recover. Grade both with identical protected positive and negative controls. Stop on a pass or the authorized limit. Record runs with no pass separately.
3. Collect input (including its cached subset), output (including reasoning), elapsed time, first verified pass, attempted and duplicate work, and accepted outcomes. Sum turn deltas once across all roles. Separately report chat and a matched no-chat control. Keep approval and usage accounting unchanged. Require comparable quality and fewer total tokens to claim efficiency. Do not treat a smaller request, fewer calls, or a faster response alone as proof.
4. Require an explicit aggregate allowance and headroom for active turns before live comparison. Neither a direct CLI session nor a budget increase is authorized by this record.

### Offline evidence

The mounted one-slot and two-slot batch controls plus the two-slot chat variant use the same synthetic tasks. The controller accepts one implementation and records one finding. Chat settles while both workers are submitted. Reapplying its receipt leaves both research turns unchanged and charges once. These fixtures measure state transitions only. Live worker overlap, renewal, steering, publication, suspension, restoration and withdrawal remain open.

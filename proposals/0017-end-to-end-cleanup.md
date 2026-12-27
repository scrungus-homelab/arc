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
| [0014](archive/0014-unified-campaign-runtime.md) | Fleet convergence, paused upgrades and migration 7 recovery are now supplemented by the [isolated release rehearsal](#isolated-runtime-upgrade-on-2026-12-27). | Done on 2026-12-27. |

## Recovery and exit

1. Capture a read-only baseline. Check existing unconfirmed usage against durable receipts. Settle proven outcomes once. Preserve unmatched holds and document the operator decision needed. Do not replay a provider request to reconstruct a receipt.
2. Rehearse expiry, missing delivery, stale writes and failed rollout with fixtures before live tests. Add regression coverage for each defect and rerun the affected path. Treat unavailable live evidence as pending.
3. Stop on unexpected spend, identity mismatch, uncertain publication or changed scope. Reconcile before retrying. Withdraw test access and verify the original workspace is unchanged.
4. Close each source proposal against its row, link evidence and archive it once verified. Close this effort when all rows have a recorded outcome and any deferred scope has an explicit decision. Framework improvement, replay and mission design remain independent.

## Verification record

The forced two-worker workload tests coordination and accounting. [0018](0018-token-efficiency.md) owns the architectural review and plain Codex comparison. Run the efficiency review before resuming live research verification here. Reuse the resulting architecture for those trials. Independent offline verification can proceed in parallel.

### Live baseline on aede432

A regular user signed in and selected the authorized empty repository. The synthetic objective required a single JSON file, a separate arithmetic report and primary evaluation. The Mastermind queued both investigations. A concurrent question about the gate and acceptance returned in 35.4 seconds during the same planning operation. The answer correctly reported no accepted result but lacked the configured comparison rule.

| Receipt | Uncached input | Cached input | Output | Total |
| --- | ---: | ---: | ---: | ---: |
| Planning | 23,242 | 122,412 | 1,321 | 146,975 |
| Chat | 11,889 | 44,476 | 210 | 56,575 |
| Combined | 35,131 | 166,888 | 1,531 | 203,550 |

The planner issued 20 MCP calls with 4,626 recorded response bytes. Four reads failed, three at the full-repository boundary for the empty revision and one for a missing file. The ledger settled both receipts without a hold. The campaign exceeded its initial 180,000 reservation budget by 23,550 and paused before a worker started. Zero grades and zero publications. There is no time to a verified pass. Evidence is in the isolated campaign's first arc_turn, arc_mcp_call, arc_message and arc_work records. Cached input is part of input. No per-tool token attribution is available.

### Offline evidence

The mounted one-slot and two-slot batch controls plus the two-slot chat variant use the same synthetic tasks. The controller accepts one implementation and records one finding. Chat settles while both workers are submitted. Reapplying its receipt leaves both research turns unchanged and charges once. These fixtures measure state transitions only. Live worker overlap, renewal, steering, publication and withdrawal remain open. The following isolated rehearsal covers runtime suspension and restoration.

### Isolated runtime upgrade on 2026-12-27

**0014 closed.** The rehearsal used the released controller images for [35a4dec](https://github.com/scrungus-homelab/arc/commit/35a4decc6237cbec43a9dfe6eb0677c0f5a966f2) and [dd89469](https://github.com/scrungus-homelab/arc/commit/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d) in an isolated Kubernetes deployment with persistent PostgreSQL and local Git. The controller ran on demand with scripted jobs and no external network access. No live user, inference, remote write or fleet outage was involved.

1. Run `Mounted.test_personal_automatic_publication` on the earlier image. Preserve the schema and Git store after recovery from a lost push acknowledgement. The approved campaign retained running intent with two finished work records, three settled turns, 9 tokens spent from 32,000 and no outstanding work. The accepted change appeared on `arc/research` and `main` stayed unchanged.
2. Dump the database schema and copy Git. Scale the deployment to zero, verify no pod remains and bring it back on the same volume. Inject a failing readiness probe on the new image, confirm the rollout cannot complete, roll back and then promote the healthy image. Apply migrations twice. Restore the dump and Git copy separately and repeat the comparison.
3. At return, failed readiness, rollback, healthy promotion and independent restore, all 55 tables and both Git tips matched the original snapshot. The comparison hashed sorted JSON rows for each table and included both commit IDs. The combined SHA-256 was `f92ca07d4176297fb8b5a0c832a4fbac997c9318be9dd37475e371bb9bbf2211`. It identifies this run only. Private comparison logs are indexed by stage under `before.log`, `return.log`, `failed.log`, `rollback.log`, `healthy.log` and `restored.log`.
4. Both releases refused migration with legacy work in flight, allowed a compatible subscription image change and rejected resume with a changed evaluator pin. In a separate interrupted collection test, the migration guard rejected a simulated incompatible format. The original format was restored by transaction rollback. Pause and controller replacement drained the submitted operation to a terminal failure with one debit of 3 tokens, no unknown usage and no replacement dispatch. Two migration passes then succeeded. See `Research.test_pre_upgrade_migration_refuses_legacy_inflight_work`, `test_resume_across_subscription_upgrade`, `test_resume_rejects_changed_grader` and `Mounted.test_collected_before_upgrade_uses_original_prompt`.

### Additional synthetic checks on 2026-12-27

[Verification tests on dd89469](https://github.com/scrungus-homelab/arc/commit/4a05b543470c4c9e540c76e42398cc6c7db629ae) extend the runtime check above and cover two independent boundaries.

- **0006** — Router `TestIsolation` restored a regular session, rotated its token under regular membership, retained its original expiry and CSRF binding, denied both administrator endpoints, isolated requests by workspace and rejected the logged-out session. Three race-enabled runs passed with a simulated issuer. Live renewal and logout still need the test account holder.
- **0007** — `Scope.test_prior_success_does_not_authorize_later_operations` allowed a scoped write callback once, refused a replacement repository with the same name and refused a suspended installation. The GitHub responses were simulated. The live test still needs a graded publication and verification after withdrawal of GitHub App access.
- **0003 and 0009** — The [matched chat control](https://github.com/scrungus-homelab/arc/commit/75e92714c0eec4d888b445e68ebc566124590fc6) delivered a scripted reply while both worker turns were submitted. Replaying the receipt left both worker records unchanged. The one-slot and two-slot controls each settled 12 tokens. The chat variant settled 15 with no chat reservation left. Each run produced one reviewed change and one finding. In the separate chat ledger tests, uncertain delivery retained its hold and recovery used receipt lookup without repeating inference. Provider timing, real charges and steering under load remain open.

The private 0017 rehearsal record for 2026-12-27 includes `final.log` (515 Linux tests), `joint.log` (eight focused tests including the two additions), `race.log` (router), `cpu.log` (smoke), `gates.log`, `newgates.log` and `drain.log`. The runs overlap. The database and Git fixtures were disposable.

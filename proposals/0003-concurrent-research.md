# 0003 — Concurrent autonomous research

**2026-12-26** Remaining acceptance work is tracked in [0017](0017-end-to-end-cleanup.md). The original design and rollout record follow.

**Status** Accepted · **Proposed** 2026-12-22 · **Decision recorded** 2026-12-25 · **Original baseline** [a320ac0](https://github.com/scrungus-homelab/arc/tree/a320ac0fa4ee1989d8cbbd1bcd3fd0b96f7efe4d) · **Reviewed against** [afea6e8](https://github.com/scrungus-homelab/arc/tree/afea6e86be76fa9b033acdc3d100f157f136d362)

## Decision and scope

Adopt one scheduler for every campaign. The mastermind decides which investigations are worth pursuing, how they differ, their priorities and dependencies, and when to request workers or an analist review. The controller deterministically claims ready work, enforces permissions and capacity, reserves the campaign budget and reconciles results. Each campaign has one logical mastermind, at most one active analist and as many independent workers as can usefully run within those limits.

The first milestone is two workers making independent progress **in one campaign**. When one reports, the mastermind can reconsider the plan before the other finishes. Keep evidence, costs and workspaces separate. Preserve one publication writer per repository. This records the design agreement for 0003. The implementation has reached synthetic rehearsal. Live provider and release verification remain open.

## What should become possible?

Consider a campaign improving a lookup algorithm. Its director queues two independent questions. Two inference slots are enough for the following sequence.

| Event | Slot 1 | Slot 2 | Independent evaluation |
| --- | --- | --- | --- |
| Director finishes planning | A investigates a new index | B profiles input ordering | Idle |
| B reports that inputs arrive sorted | A continues | Director reviews B's evidence | No candidate from B |
| Director queues a simpler approach | A continues | C removes redundant sorting | Idle |
| C submits an implementation | A continues | Available for another campaign | C is graded |
| C passes and advances the research tip | A finishes against the old base | Director considers A's result | A's old result cannot overwrite C |

The director did not wait for A, and B did not need a code change to influence C. This is the behaviour to demonstrate. Running two unrelated Codex processes alone would leave the research question unanswered.

## What already exists and what changes

These are properties of the reviewed main branch. Available capacity on a deployment still depends on its configuration and runtime checks.

| Existing capability | Work for 0003 |
| --- | --- |
| [Mounted slot admission](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/capacity.py), independent turn journals, a single credential owner and a [two-campaign test](https://github.com/scrungus-homelab/arc/blob/afea6e8/tests/test_mounted.py) | Reuse those capabilities for overlapping activities in the same campaign. Keep conversational sessions and accounting separate. |
| The [planning index](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/schema.sql) still allows only one active non-evaluating operation per campaign. [Live execution](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/live.py) normally pairs a mastermind and a worker. Some submitted grades can already overlap planning. | Give planning and each investigation independent operation identities, eligibility and settlement. Retain the existing evaluator and release slots independently of compute. |
| [0004](archive/0004-agent-directed-context.md) provides MCP tools, investigation priorities, revision checks, follow-ups and artifact references. The [graph](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/graph.py) already fingerprints investigations, selects eligible work under lock, checks dependencies and tracks a wake cursor. | Make simultaneous claims, priority changes and wake-ups safe. Give the mastermind a consistent view of outstanding work and detect avoidable overlap before dispatch. |
| [0001](archive/0001-adaptive-evaluators.md) defines independent analist reviews, evaluator qualification and the protected primary acceptance gate. [0002](archive/0002-campaign-knowledge.md) supplies PostgreSQL claims, challenges, imported leads and a settled observation timeline. | Schedule reviews alongside research, use shared evidence to avoid repeats and preserve the existing voting, validation and publication rules. |
| [Campaign control](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/control.py) uses budgets, and the fleet view reports active reservations. Launch checks still account for paired turns. | Reserve and settle each activity atomically against one campaign balance. Add a campaign concurrency limit to creation, configuration and the dashboard. |

There is no new inference service, credential store or AI decision in the controller. No dependency on [deterministic replay](0011-deterministic-replay.md).

## Scheduling model

| Scope | Responsibility |
| --- | --- |
| Controller | Allocate available inference and compute capacity fairly, enforce resource limits, reconcile Jobs and settle receipts. |
| Campaign | Own one logical mastermind, objective, approval, strategy, evidence, investigation frontier and allowance. |
| Investigation | Own a claim, scoped context, immutable starting revision, private workspace, execution record and outcome. |
| Repository | Serialise changes to the accepted research branch under the existing lease. |

A mastermind remains a logical role reconstructed from its own campaign state on each turn. Several campaigns may have active masterminds at the same time. Within a campaign, at most one mastermind turn may reserve or commit a planning decision at a time. No model receives another campaign's context, observations or claims merely because the two share capacity.

### Three activities, one reconciliation loop

1. **Plan when evidence changes.** Reserve a director turn with the campaign approval, current graph cursor and a snapshot of queued and active work. The director may propose zero or more investigations, reprioritise queued work, request follow-ups or recommend stopping. It can see what other workers are already testing.
2. **Claim ready work whenever capacity is free.** Workers consume eligible investigations from the persistent frontier. A queued item does not require another director call to launch. Respect explicit dependencies, priority and queue age. Give each worker the evidence relevant to its question, a fresh mounted workspace and a fixed base. Replication requires a distinct, intentional investigation.
3. **Grade candidates independently.** A report-only investigation completes with evidence. A candidate queues its own review against its original base. Release the inference slot after the worker's usage is settled. The grade can wait for CPU or GPU capacity without occupying that slot. Preserve approved overlap restrictions, isolation, GRM admission and the measurement-only status of seed batches.

### When to wake the mastermind

The mastermind sets a notification policy when delegating. Workers can request attention. Only the deterministic controller can admit a planning turn. Recording an event and requesting a wake are separate decisions.

| Event | Controller behaviour |
| --- | --- |
| Ordinary finding, progress update, tool call or imported lead | Record only. |
| Investigation settles, including a report without a candidate | Request review by default. Respect the assignment's completion or batch policy. |
| Evaluation settles | Request review by default. Include a batch member's required grade in its completion condition when using batch review. |
| Knowledge challenge | Request review only when the challenged claim is linked to active work or its dependencies. |
| Early report of an invalidated assumption or execution blocker | Apply the escalation checks below. |
| Operator guidance | Give review high priority. Preserve pause, stop and approval controls. |

**Delegation policy.** On `investigations.create`, the mastermind may set `wake_policy.on_completion` and an allowlist in `wake_policy.early_escalations`. With no policy, review completion and allow no early escalations. A worker cannot change the policy. For example, a profiling assignment might allow both early categories.

```json
{
  "expected_output": "report",
  "wake_policy": {
    "on_completion": true,
    "early_escalations": ["invalidated_assumption", "execution_blocked"]
  }
}
```

For a batch of ten experiments, the mastermind can request one review when the group settles. Persist the group and its membership. Suppress individual completion and grade wakes for its members. Include failures, cancellations and blocked dependencies in the review so an unsuccessful member cannot leave the group waiting forever. Operator guidance and eligible early escalations remain independent.

**Early escalation.** Extend `research.record_finding` with an optional structured request. For example, a worker that measured the cost of sorting could submit the following finding.

```json
{
  "title": "Sorting dominates construction time",
  "body": "Allocation took less than 2% of the measured runtime.",
  "escalation": {
    "category": "invalidated_assumption",
    "affects": [87, 91],
    "reason": "Both investigations assume allocation dominates runtime."
  }
}
```

Derive the sender and source investigation from the authenticated turn. Require an allowed category, a reason and valid affected investigations in the same campaign. At least one must still be active or queued. Check permitted evidence references, deduplicate equivalent signals across request IDs and enforce a controller-owned rate limit per source investigation. A different request ID cannot bypass the limit. Return the disposition and reason. Keep valid findings available even when the controller suppresses notification. Reject unauthorised references. Never accept an unconditional `notify_mastermind` switch.

Persist eligible early signals immediately as provisional. Preserve provenance if the worker fails or corrects its report. No raw live transcripts, automatic validation or grading. The controller checks structured eligibility. The mastermind judges scientific importance.

**Admission and recovery.** Coalesce eligible events into one pending review per campaign. Record what the mastermind actually saw using the graph cursor. Eligible events received during planning cause at most one subsequent wake, including across restart. Exclude the mastermind's own planning writes from wake triggers. Never interrupt a healthy worker to free a slot. Recheck relevance, approval, pause state, frontier revisions, available capacity and the normal token reservation before dispatch. A pause always wins.

If the campaign has no runnable or outstanding work and new settled evidence or unresolved blockers need direction, schedule one fallback review even if individual notifications were disabled. Remember the reviewed state across restarts. An unchanged idle queue, explicit conclusion or exhausted allowance cannot create a planning loop.

Agents communicate through the exploration graph, knowledge graph and MCP. Keep one active planning turn and one active analist turn per campaign. Preserve independent analist judgement and existing methodology limits. Use the same approved primary evaluator for acceptance.

### Avoid duplicate work before it starts

1. **Plan distinct assignments.** Show the mastermind queued, claimed, running, awaiting-grade and recently completed investigations with their questions, owners, bases, evidence, expected outputs and intended change areas. Include relevant 0002 results and outstanding challenges. Before creating work, search for an existing answer, implementation or reusable artifact. The mastermind explains what new information each parallel assignment should produce.
2. **Reuse before repeating.** Attach existing measurements or artifacts, add a follow-up or reprioritise queued work. If B needs A's result, link it with `depends_on`. When A settles, recheck whether B is still needed. Use an explicit `replicates` link and rationale for independent confirmation. Preserve the original and replication as separate evidence.
3. **Check overlap deterministically.** Retain request idempotency and the existing campaign fingerprint for normalised title, body and metadata. Show potential matches based on shared targets, hypotheses, input artifacts or intended edit areas. A shared file alone is weak evidence of duplication. The mastermind judges differently worded tasks and decides whether to combine, sequence or run them separately. The controller performs no semantic inference.
4. **Claim once.** In the dispatch transaction recheck revision, dependencies, active ownership, pause state, budget and capacity. Only one live owner may claim an investigation. If relevant work has overtaken a queued task, surface that change to the mastermind before launching conflicting work. Never silently redirect a running worker. Withdraw redundant queued tasks or request cooperative cancellation.
5. **Share discoveries early.** If two independent lines converge, flag the finding, share the artifact and narrow or withdraw remaining work. Keep the work and costs already incurred visible.

For example, A changes the index representation and B removes redundant input sorting. Both start at revision R and may pass independently. Once A publishes, B's grade still describes R plus B. It says nothing about how A and B interact. Reuse B's patch on the new tip, resolve any conflicts and run the primary evaluator again. The mastermind need not commission a second investigation just to recreate B's patch. If the two investigations were expected to change the same invariant, sequence them at planning time.

### Investigation tools under concurrent scheduling

Keep the existing [MCP contracts](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/mcp/registry.py) and role permissions.

#### Four new tools

| Tool | Roles | Behaviour |
| --- | --- | --- |
| `agents.list` | Mastermind, analist, workers | Show campaign-local agent IDs, roles, assignments, starting revisions, targets, elapsed time, execution state and occupied versus effective slots. Exclude private sessions and credentials. |
| `investigations.check_overlap` | Mastermind, analist, workers | Compare proposed title, targets, hypothesis IDs and artifact IDs with active and historical work. Return related IDs and deterministic match reasons, including text matches, shared inputs, findings and exhausted approaches. This read neither claims work nor reserves capacity. |
| `investigations.cancel` | Mastermind | Require ID, expected revision and reason. Cancel queued work immediately, request cooperative cancellation of active work and reject completed work. Preserve evidence and charges. Release reservations only after reconciliation. |
| `campaign.capacity` | Mastermind, analist | Show campaign budget, ceiling, spent, reserved and available tokens, configured and effective inference limits, occupied slots, and queued and running evaluations. This snapshot grants no reservation. |

#### Five existing tools to extend

| Tool | Concurrent behaviour |
| --- | --- |
| `investigations.list` | Include owner, dependencies, priority, revision, base, intended scope, expected output, pending evaluation and cancellation state. Use consistent pagination or ask for a refresh. |
| `investigations.create` | Preserve current fields and add structured `targets`, `expected_output`, `depends_on` and `wake_policy`. Return the ID, disposition and overlap warnings. Reuse the existing ID for duplicates. Workers propose linked follow-ups. Only the mastermind schedules agent-proposed work and sets notification policy. Preserve operator controls. |
| `investigations.reprioritise` | Mastermind only. Check queued state and expected revision atomically. A competing claim or edit requires a fresh read. |
| `investigations.exhaust` | Mastermind only. Close a queued direction at the expected revision without altering related active investigations. |
| `research.record_finding` | Preserve ordinary recording. Permit a worker to request early attention through the structured escalation checks above. |

**Assignments are asynchronous.** A create call returns as soon as the queue decision is durable. The mastermind can keep planning or end its turn. It never waits for the worker, dependencies or grade. A blocked item consumes no inference slot or token reservation. The controller checks dependencies before dispatch, rejects cycles and surfaces failed prerequisites for replanning. Results arrive through the exploration graph.

| Expected output | Deliverable |
| --- | --- |
| `report` | Evidence and findings without a candidate or automatic grade. |
| `implementation` | A candidate change for independent evaluation. |
| `experiment` | A hypothesis test with conditions, observations and outcome. |
| `replication` | An independent check linked to the original investigation through `replicates`. |
| `integration` | A candidate combining retained implementations against the current base for fresh evaluation. |

These fields describe intended work. They confer no authority to launch agents, bypass grading or change budgets. Only the controller claims work. Use durable graph records for coordination. Direct agent spawning, killing, private messaging, slot allocation and budget increases are outside the MCP surface.

Bind writes to the originating turn and request ID. Reject a different payload under the same key. Preserve artifact bindings across priority changes and recheck them at dispatch.

### Campaign settings and admission

Expose **Maximum concurrent research turns** in both **New campaign** and **Campaign settings**. Explain that each active mastermind, analist or worker uses one slot. Evaluator Jobs use separate compute capacity. Campaign chat follows its own capacity and accounting rules.

- Default to **Auto** for new and existing campaigns. Auto permits all supported profile slots subject to ready work, budget and fair sharing. Allow an explicit integer from one through the supported maximum, initially two. One serialises inference through the same scheduler. There is no separate concurrency enablement flag per campaign.
- Persist the selection in campaign configuration. Use normal revision, pause, policy and approval checks. Validate values server-side. Show configured limit, effective limit, occupied slots and the reason any ready work is waiting. If the profile becomes constrained, preserve the selection and drain existing turns safely.
- Enforce both campaign and shared profile limits. A campaign setting cannot provision capacity. Two campaigns set to two still share two slots on a two-slot profile. A one-slot profile stays safe. Read supported limits from capability data so future runtime expansion does not require a new scheduling mode.
- Give ready campaigns a turn in round-robin order before granting additional work to a busy one. Within a campaign prefer a pending mastermind wake on the next free slot, then service waiting eligible workers or analist reviews before another planning wake can starve them. Never reserve an idle slot permanently for a role.
- Allocate workers dynamically from ready independent work. Two workers may occupy both slots. If the mastermind or analist is running on a two-slot campaign, at most one other research turn can run. Enforce all existing resource, credential, evaluation and isolation limits.

## State, cost and recovery

### Durable work identities

A small implementation can reuse `arc_work` with an explicit activity kind. Give each director turn and each claimed investigation its own operation ID. Link the investigation to its proposing graph node, even if it was queued several planning turns ago. Keep the grade attached to its worker operation through the current review record. Separate evaluation scheduling does not require a new evaluator service.

In one fenced database transaction, recheck approval and capacity, claim the eligible item, reserve its allowance and persist the operation and sealed input identity. Roll back the claim if any part fails. Dispatch after commit. Do not hold database locks across model calls or Kubernetes operations. Enforce uniqueness for the active director per campaign, the active owner of an investigation and each occupied inference slot. Keep claim history after cancellation.

### Independent receipts and shared authentication

- Use an operation and role for the logical inference identity, with an attempt and manifest for each delivery. Scope pending markers and execution locks to that identity. Keep a durable receipt before releasing a reservation. Reconcile the original Job UID and receipt after interruption. Never retry an ambiguous provider call merely because a slot timed out.
- Reuse the [credential owner](https://github.com/scrungus-homelab/arc/blob/afea6e8/arc_lab/controller/codex_server.py), existing isolated session journals and renewal fencing. Never copy credentials into agent workspaces. Verify simultaneous expiry, crash recovery and rollback on the supported runtime. If capacity or charge identity is uncertain, block further admission under existing safety rules and let already active siblings reconcile.

### Reserve before spending

Use one campaign budget without fixed role percentages. Reserve the next eligible activity individually, including planning and report-only work. Do not require a second turn merely to settle or publish an existing result. For each campaign, available tokens equal the smaller of its approved budget and ceiling, less settled usage and outstanding reservations. Check and reserve atomically across both director and worker turns. With 1,000 tokens left and two simultaneous requests for 600, only one may start. Record actual usage once, including known failed-turn usage. Reservations cannot enforce an exact mid-turn token cap. On overrun, charge the real amount, stop new admissions as needed and reconcile outstanding work.

Keep uncertain charges reserved and honour existing campaign blockers. Another campaign may continue only when its capacity and the shared profile are known safe. Show active roles, claimed investigations, waiting grades, spend, reservations and blockers separately. A single campaign activity label cannot describe concurrent work.

### Publish, pause and conclude

- **Two candidates pass from the same base.** The first eligible publication advances the tip under lease. Keep the other's result as evidence for the old base. Require explicit integration and fresh grading against the new tip before publication, even for a clean Git merge. Do not automatically commit the first passing result if another acceptance condition is unmet. Never transfer a verdict to a changed candidate.
- **An investigation becomes redundant.** Withdraw queued work immediately. For an active Job, record cancellation intent, respect the supported stop or drain path and account for partial work. Cancellation alone cannot release a reservation or certify a result.
- **The queue is temporarily empty.** Outstanding workers, grades or unprocessed events may produce new work. Do not infer completion from an empty frontier. An explicit conclusion stops new claims and drains accepted work under existing policy. Preserve late findings and surface unresolved dependencies.
- **An operator pauses or stops the campaign.** Fence new dispatch and publication under existing approval rules. Collect receipts and reconcile any already-started publication. A stale director result cannot reopen the campaign. Resume requires the normal policy checks.

## Delivery and acceptance

### First PR — prove concurrent research offline

Use disposable PostgreSQL, a temporary Git repository and a deterministic fake runtime with explicit completion signals. Extend [controller](../tests/test_controller.py), [exploration](../tests/test_exploration.py) and [live controller](../tests/test_live_controller.py) tests. Exercise the actual reservation and reconciliation code. Exercise the existing slot and journal protocol without real provider calls.

- [x] Create and edit campaigns with Auto, one and two slots. Enforce the shared cap, reject invalid settings, test a capacity reduction and confirm that one slot uses the same scheduler.
- [ ] Submit identical work concurrently, two differently worded tasks with overlapping targets, separate changes to one file and a deliberate replication. Verify a single owner per investigation, deterministic overlap hints and distinct evidence for authorised replications.
- [x] Occupy one slot with the analist. Verify a second analist cannot start, worker progress remains possible and the mastermind cannot cast the analist's vote.
- [ ] Verify role permissions on all nine tools. Check that overlap and capacity reads cause no dispatch, reservation or cross-campaign disclosure. Race cancellation against completion and verify one settlement.
- [x] Queue all five output types without waiting for results. Hold two prerequisites open and verify their dependent consumes no slot or reservation. Reject cycles and surface failed prerequisites.
- [ ] Repeat an eligible escalation with fresh request IDs, then fail its worker. Verify one early wake, visible provisional status and no validation or grade. Exercise disallowed categories, inactive targets, foreign IDs, rate limits, unrelated challenges and ordinary progress updates.
- [ ] Run ten experiments with a single batch review, including a failed member and a pending grade. Verify one completion review. Disable individual notifications and verify one fallback when direction is needed, with no recursive or idle wakes after restart.
- [ ] Fill both slots, submit operator guidance and a burst of findings, then release one slot. Verify coalescing, no preemption and normal reservation checks. Repeat with insufficient budget and a paused campaign.
- [ ] Race an MCP priority update against a worker claim. Verify a single serial order, no active reassignment and rejection of worker priority writes. Retry a lost create acknowledgement after dispatch and verify one investigation and one reservation.
- [x] One director queues A and B. Both reach running state with distinct workspaces before either is released. Two competing claims for B produce one owner.
- [x] Hold A open. Complete B with a report only. The director sees B's evidence and A's active claim, and C starts before A finishes. Verify no grade for B.
- [ ] Deliver two more events during planning. Observe one subsequent director wake with both events, including across a controller restart. A concurrent operator pause wins over stale planning output.
- [ ] Race reservations against the last allowance. Replay a receipt and verify one charge. Run two campaigns with distinctive synthetic evidence and confirm no cross-campaign context or indefinite starvation.
- [ ] Finish two passing candidates out of order. Verify one tip update, retained stale evidence and no automatic publication of the second candidate. Integrate the retained patch and verify fresh grading without repeating the investigation. Repeat with a one-slot cap as a regression control.

### Offline rehearsal record

The implementation branch `feature/0003-concurrent-research` includes the
campaign chat and recovery work through `09a6f38`. Chat and research holds
reduce the same available balance. A running campaign can use its final
single-turn allowance for review. The initial start check still allows for
a director and worker pair. Explicit asynchronous assignments and parallel
workers have separate operation IDs. The immediate handoff for an implicit
single task retains its original operation with separate receipts.

Disposable PostgreSQL and local Git rehearsals used synthetic mounted Jobs.
The two-slot fixture started a patch on cycle 9 while a report remained open
until cycle 35. Its first acceptance arrived on cycle 16, compared with cycle
47 at one slot. Both configurations charged 12 synthetic tokens, produced one
finding and graded one patch. Submitting the same assignment under a second
request ID created no duplicate worker. These cycle counts measure the test
scheduler only. They cannot establish a real provider speedup.

The competing-candidate rehearsal kept one stale pass after the first
publication. An explicit integration read both retained implementations,
applied a new patch on the advanced base and passed a third grade. A separate
cancellation rehearsal replaced the leader after a provisional finding,
suppressed a second early escalation, drained the worker and replayed its
receipt without another charge.

The controller release checklist records the matched workload. Keep this
proposal active through the independent runtime and deployment checks.

### Subsequent gates

1. **Runtime safety.** Exercise concurrent synthetic Jobs, operation journals, rate limiting, renewal, crashes and lost delivery. Test [session](../tests/test_session.py) and [subscription Job](../tests/test_subscription_jobs.py) recovery. A live provider rehearsal requires its own approved allowance. Demonstrate two simultaneous inference turns and independent settlement before enabling concurrency on that profile.
2. **Integration.** Repeat the worked example through mounted execution with isolated grading. Exercise two campaigns, queued dependencies, pause, cancellation, stale publication and [seed batch recovery](../tests/test_batches.py). Preserve the independent evaluator boundaries in [0001](archive/0001-adaptive-evaluators.md).
3. **Value.** Compare one versus two slots on matched workloads and equal total token and compute allowances. Measure time to first independently confirmed improvement, useful findings, duplicate investigations, stale candidates, queue delay by campaign and actual spend. Faster dispatch alone is insufficient evidence of better research.

### Migration and rollback

Add activity identities and reservation records before changing uniqueness constraints. Rehearse migration twice on a disposable copy. Keep existing operation IDs, receipts and old journal entries readable. Resolve absent settings to Auto. Preserve existing budget ceilings, explicit policy limits and approvals. Never restart a paused campaign or bypass reapproval for a changed policy. Drain legacy work and resolve any global pending marker before switching a profile. The legacy launcher must never run alongside the new journal protocol for the same profile.

To roll back, stop admissions, drain and reconcile every outstanding attempt, verify ledger totals and Git tips, then return to one slot. Changing a limit does not cancel existing work. Restore old code or indexes only after verifying compatibility with retained records. Keep the [release checks](../docs/controller-validation.md) separate from permission to start a product campaign.

## Decision record

On 2026-12-25 the operator agreed to the scheduling model, shared budget, independent roles, evidence-driven wake-ups, cooperative cancellation, fair scheduling and integration rules. Campaign concurrency must be configurable during creation and later in settings. Prevent avoidable duplication during planning and preserve independent results when concurrent candidates share a base.

The operator also agreed to asynchronous deliverables and mastermind-selected notification policies within deterministic controller limits. Workers may request attention without spending authority.

Implementation should measure duplicate work, starvation and stale results during the synthetic rehearsal. Record any proposed change to the agreed scheduling rules before rollout.

This proposal authorises no deployment, provider spend, campaign start or change to an existing approval.

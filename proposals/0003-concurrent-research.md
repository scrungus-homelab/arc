# 0003 — Concurrent autonomous research

**Status** Proposed · **Date** 2026-12-22 · **Baseline** [ARC at a320ac0](https://github.com/scrungus/arc/tree/a320ac0fa4ee1989d8cbbd1bcd3fd0b96f7efe4d)

**Decision requested** Agree on one authoritative mastermind per campaign, independently scheduled investigations and evaluations, and bounded inference capacity shared across campaigns. Start with a synthetic demonstration of two workers in one campaign.

## Executive summary

A campaign should be able to investigate several hypotheses at once. When one worker discovers something important, the mastermind should be able to change direction while the other workers continue. A slow experiment should delay only the work that depends on it.

Keep ARC's existing controller, PostgreSQL, research graph and Kubernetes Jobs. Split the current sequence of mastermind, worker and grade into independently schedulable activities. The campaign owns its strategy, context, queue and budget. The controller decides when capacity is available. It never combines different campaigns into one model conversation.

The principal risks are spending an allowance twice, losing evidence after a crash and publishing a result against a base that has changed. Reserve resources before launch, keep an independent record of every turn and retain one publication writer per repository. Keep serial execution as the default until the concurrent path has been demonstrated safely.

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

## Why the current loop serialises work

At the baseline revision there are three independent constraints.

- [Controller admission](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/control.py#L304-L352) and the [planning index](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/schema.sql#L76-L110) allow one active planning operation per campaign. An eligible submitted evaluator can release that lane.
- [Live execution](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/live.py#L458-L603) normally runs the mastermind, one worker and an optional grade under one operation. The global subscription slot also prevents inference in another campaign.
- [The launcher](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/session.py#L562-L625) holds a profile-wide lock during execution and records one shared pending intent. [Renewal](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/renew.py#L52-L66) coordinates with that lock. Mounting the same credentials into more pods leaves these constraints in place.

Raising controller capacity alone cannot change the sequence. Removing the locks alone would discard recovery guarantees. No new broker, authentication service or long-running agent process is proposed.

## Scheduling model

| Scope | Responsibility |
| --- | --- |
| Controller | Allocate available inference and compute capacity fairly, enforce resource limits, reconcile Jobs and settle receipts. |
| Campaign | Own one logical mastermind, objective, approval, strategy, evidence, investigation frontier and allowance. |
| Investigation | Own a claim, scoped context, immutable starting revision, private workspace, execution record and outcome. |
| Repository | Serialise changes to the accepted research branch under the existing lease. |

A mastermind remains a logical role reconstructed from its own campaign state on each turn. Several campaigns may have active masterminds at the same time. Within a campaign, at most one mastermind turn may reserve or commit a planning decision at a time. No model receives another campaign's context, observations or vault merely because the two share capacity.

### Three activities, one reconciliation loop

1. **Plan when evidence changes.** Reserve a director turn with the campaign approval, current graph cursor and a snapshot of queued and active work. The director may propose zero or more investigations, reprioritise queued work, request follow-ups or recommend stopping. It can see what other workers are already testing.
2. **Claim ready work whenever capacity is free.** Workers consume eligible investigations from the persistent frontier. A queued item does not require another director call to launch. Respect explicit dependencies, priority and queue age. Give each worker the evidence relevant to its question, a fresh mounted workspace and a fixed base. Replication requires a distinct, intentional investigation.
3. **Grade candidates independently.** A report-only investigation completes with evidence. A candidate queues its own review against its original base. Release the inference slot after the worker's usage is settled. The grade can wait for CPU or GPU capacity without occupying that slot. Preserve approved overlap restrictions, isolation, GRM admission and the measurement-only status of seed batches.

Use existing [graph selection and wake-up logic](https://github.com/scrungus/arc/blob/a320ac0/arc_lab/controller/graph.py#L658-L691) as the starting point. Coalesce events received while a director is busy into one subsequent wake. Advance only through events represented in the reserved snapshot. Check expected frontier revisions before applying a decision so a late response cannot overwrite an operator pause or redirect an already claimed worker.

Start with settled reports, evaluations and operator guidance. When [0002](archive/0002-campaign-knowledge.md) is available, selected observations can also wake the director. Suppress duplicate or noisy events. New guidance goes into a follow-up or an explicit cancellation request. Never silently change the task underneath an active experiment. Neither Obsidian nor deterministic replay is a dependency.

### Investigation tools under concurrent scheduling

[0004](archive/0004-agent-directed-context.md) provides MCP access to the existing frontier. Keep the same tool names when scheduling becomes concurrent. This proposal owns the following additional behaviour.

| Proposed call | Concurrent behaviour |
| --- | --- |
| `investigations.list(status?, cursor?)` | Both roles see authorised work with investigation ID, state, dependencies, priority and revision. Distinguish running workers from pending grades. Bind pagination to a frontier snapshot or return a refresh request if it expires. |
| `investigations.create(question, reason, request_id, priority?, depends_on?, replicates?, artifact_ids?)` | A director queues eligible work with optional [output references](archive/0004-agent-directed-context.md#what-enters-the-model-context) bound to that investigation. Preserve them across reprioritisation and recheck them at dispatch. A worker proposes a linked follow-up for review. Recheck campaign state and dependencies at commit. Return the ID and disposition. Only the scheduler may reserve capacity and claim work. |
| `investigations.reprioritise(id, priority, expected_revision, request_id)` | Director only. Compare revision and queued state atomically with the update. A competing claim, pause or operator edit prevents the stale change. Return a conflict and require a fresh read. |

Bind writes to the turn and deduplicate by operation and request ID before retrying. A retry after dispatch returns the recorded outcome without creating more work. Reject a different payload under the same key. Coalesce director wake-ups for committed changes. Never redirect an active worker through a priority change.

### Keep admission simple

Use a global inference limit, a per-campaign worker limit and existing compute limits. A director consumes an inference slot too. Initially test two slots and two workers per campaign. When all slots are busy, a pending director can use the next available slot without interrupting healthy workers. Rotate between eligible campaigns before granting more work to a busy one. Use bounded priority for director wake-ups so a stream of findings cannot starve workers.

With one slot and one worker, provide a serial comparison mode. Existing campaigns stay on their original scheduling contract until explicitly enabled. Preserve the current meaning of approved turn limits there. In the concurrent mode, require explicit limits for director turns and investigations, including report-only work. Never reinterpret an approved number of sequential iterations as that many workers per direction.

## State, cost and recovery

### Durable work identities

A small implementation can reuse `arc_work` with an explicit activity kind. Give each director turn and each claimed investigation its own operation ID. Link the investigation to its proposing graph node, even if it was queued several planning turns ago. Keep the grade attached to its worker operation through the current review record. Separate evaluation scheduling does not require a new evaluator service.

In one fenced database transaction, recheck approval and capacity, claim the eligible item, reserve its allowance and persist the operation and sealed input identity. Roll back the claim if any part fails. Dispatch after commit. Do not hold database locks across model calls or Kubernetes operations. Enforce uniqueness for the active director per campaign, the active owner of an investigation and each occupied inference slot. Keep claim history after cancellation.

### Independent receipts and shared authentication

- Use an operation and role for the logical inference identity, with an attempt and manifest for each delivery. Scope pending markers and execution locks to that identity. Keep a durable receipt before releasing a reservation. Reconcile the original Job UID and receipt after interruption. Never retry an ambiguous provider call merely because a slot timed out.
- Keep the existing protected subscription profile outside worker-accessible tools. Isolate writable session state per execution. Test the pinned CLI and storage under concurrent use before choosing the simplest supported credential arrangement. Sharing a mount does not prove safe refresh behaviour.
- Coordinate credential mutation at profile scope. For the initial implementation, stop new admissions and drain active users before explicit renewal. Also test simultaneous implicit refresh and expiry during execution. If credential consistency cannot be demonstrated, keep that profile serial. Do not copy credentials into worker workspaces or fall back to paid API inference.

### Reserve before spending

For each campaign, available tokens equal the smaller of its approved budget and ceiling, less settled usage and outstanding reservations. Check and reserve atomically across both director and worker turns. With 1,000 tokens left and two simultaneous requests for 600, only one may start. Record actual usage once, including known failed-turn usage. Reservations cannot enforce an exact mid-turn token cap. On overrun, charge the real amount, stop new admissions as needed and reconcile outstanding work.

Keep uncertain charges reserved and honour existing campaign blockers. Another campaign may continue only when its capacity and the shared profile are known safe. Show active roles, claimed investigations, waiting grades, spend, reservations and blockers separately. A single campaign activity label cannot describe concurrent work.

### Publish, pause and conclude

- **Two candidates pass from the same base.** The first eligible publication advances the tip under lease. Keep the other's result as evidence for the old base. Require explicit integration and fresh grading against the new tip before publication. Never transfer a verdict to a changed candidate.
- **An investigation becomes redundant.** Withdraw queued work immediately. For an active Job, record cancellation intent, respect the supported stop or drain path and account for partial work. Cancellation alone cannot release a reservation or certify a result.
- **The queue is temporarily empty.** Outstanding workers, grades or unprocessed events may produce new work. Do not infer completion from an empty frontier. An explicit conclusion stops new claims and drains accepted work under existing policy. Preserve late findings and surface unresolved dependencies.
- **An operator pauses or stops the campaign.** Fence new dispatch and publication under existing approval rules. Collect receipts and reconcile any already-started publication. A stale director result cannot reopen the campaign. Resume requires the normal policy checks.

## Delivery and acceptance

### First PR — prove concurrent research offline

Use disposable PostgreSQL, a temporary Git repository and a deterministic fake runtime with explicit completion signals. Extend [controller](../tests/test_controller.py), [exploration](../tests/test_exploration.py) and [live controller](../tests/test_live_controller.py) tests. Exercise the actual reservation and reconciliation code. Keep production subscription locking intact.

- [ ] Race an MCP priority update against a worker claim. Verify a single serial order, no active reassignment and rejection of worker priority writes. Retry a lost create acknowledgement after dispatch and verify one investigation and one reservation.
- [ ] One director queues A and B. Both reach running state with distinct workspaces before either is released. Two competing claims for B produce one owner.
- [ ] Hold A open. Complete B with a report only. The director sees B's evidence and A's active claim, and C starts before A finishes. Verify no grade for B.
- [ ] Deliver two more events during planning. Observe one subsequent director wake with both events, including across a controller restart. A concurrent operator pause wins over stale planning output.
- [ ] Race reservations against the last allowance. Replay a receipt and verify one charge. Run two campaigns with distinctive synthetic evidence and confirm no cross-campaign context or indefinite starvation.
- [ ] Finish two passing candidates out of order. Verify one tip update, retained stale evidence and no automatic publication of the second candidate. Repeat in serial mode as a regression control.

### Subsequent gates

1. **Runtime safety.** Exercise concurrent synthetic Jobs, operation journals, rate limiting, renewal, crashes and lost delivery. Test [session](../tests/test_session.py) and [subscription Job](../tests/test_subscription_jobs.py) recovery. A live provider rehearsal requires its own approved allowance. Demonstrate two simultaneous inference turns and independent settlement before enabling concurrency on that profile.
2. **Integration.** Repeat the worked example through mounted execution with isolated grading. Exercise two campaigns, queued dependencies, pause, cancellation, stale publication and [seed batch recovery](../tests/test_batches.py). Preserve the independent evaluator boundaries in [0001](archive/0001-adaptive-evaluators.md).
3. **Value.** Compare one versus two slots on matched workloads and equal total token and compute allowances. Measure time to first independently confirmed improvement, useful findings, duplicate investigations, stale candidates, queue delay by campaign and actual spend. Faster dispatch alone is insufficient evidence of better research.

### Migration and rollback

Add activity identities and reservation records before changing uniqueness constraints. Rehearse migration twice on a disposable copy. Keep existing operation IDs, receipts and old journal entries readable. Drain legacy work and resolve any global pending marker before switching a profile. The legacy launcher must never run alongside the new journal protocol for the same profile.

To roll back, stop admissions, drain and reconcile every outstanding attempt, verify ledger totals and Git tips, then return to one slot. Changing a limit does not cancel existing work. Restore old code or indexes only after verifying compatibility with retained records. Keep the [release checks](../docs/controller-validation.md) separate from permission to start a product campaign.

## Open decisions

- Which supported credential layout passes the concurrency and renewal rehearsal on the deployed storage?
- How should the director's share of a campaign allowance be bounded without leaving ready investigations stranded?
- When is interrupting a running worker worth the risk of losing partial work? Start with cooperative draining.
- Which observations justify waking the director before a worker finishes, and how should those wake-ups be limited?

This proposal authorises no deployment, provider spend, campaign start or change to an existing approval.

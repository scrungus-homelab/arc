# Research director

## Audit before implementation

The live k3s controller and provider match the GitOps production digest for
d2169d2. The controller uses a single PostgreSQL advisory-lock leader, immutable
operation specifications, native subscription Jobs with a shared credential
volume, and separate evaluator Jobs. The active work index serializes a whole
campaign. A turn previously selected one filename and supplied one substring
replacement. Only the last finished result informed the next planner. A 4 KiB
Kubernetes termination message also constrained the result. The old CLI
SQLite campaigns are a different executor, not the cluster scheduler.

Keep the leader, admission controls, account slot, receipts, repository lease
and approval gates. Replace the live edit grammar, last-result prompt and
implicit assumption that a useful investigation must produce a patch.

## State and trust

Inspired by the [ARTEX conceptual overview](https://github.com/furs0x/ARTEX/blob/main/README_EN.md),
graph changes wake a director, intents form a frontier and each investigation
feeds subsequent decisions. ARC keeps evidence within the campaign. There is
no cross-campaign global fact store. No implementation or domain tools are reused.

PostgreSQL owns immutable nodes, typed links, provenance and content addressed
artifacts. Mutable queue state is separate. Human and model assertions are
attributed. An agent cannot confer measured or verified status. Only the
isolated evaluator's bound receipt describes an independent measurement.
A passing verdict pertains to the exact candidate and its reviewed criteria,
never all related hypotheses. A negative result keeps its implementation.
Snapshots are deltas against an immutable accepted Git base. Publication of
an independently passed child advances only arc/research under a lease.

## Interfaces and recovery

A director receives the objective, remaining resources, compact evidence,
recent events and the frontier. Native tools operate inside a projected work
tree. Prose is unrestricted by a response schema. Optional coordination files
carry graph additions, investigation priorities and lineage references.
Consolidation summaries point back to the original evidence. Reviewable policy
bounds resource use. Operator controls do not grant campaign approval.

Use transactional graph writes with receipt settlement. Reconcile by operation
and Job identity. Coalesce events behind a per-campaign cursor. Serialize
inference where the single subscription profile requires it. Reuse waiting
time for independent evaluations. Never blindly retry an unknown charge.

## Migration and checks

Drain active legacy turns before switching incompatible Job contracts. Take
a database backup. Apply additive DDL under the migration lock and retain all
old reports, approvals, blockers and receipts. Pin matching agent, controller
and evaluator images together. Reapprove a changed policy explicitly.
Exercise isolated PostgreSQL, real Git and a deterministic CPU campaign,
including restart, rejection, lineage continuation and receipt replay. Rehearse
on a separate Argo CD application before considering a production promotion.

## Operating a campaign

1. Run the [synthetic rehearsal](../runner/exploration/README.md) with disposable PostgreSQL. For local development, follow the additional test setup in [AGENTS.md](../AGENTS.md).
2. For a product, follow [campaign onboarding](campaign-onboarding.md). Review the project package, protected evaluator, paths, images, model, budget and trial allowance together. Pause and drain the previous version first. The Helm flag `subscriptionLogFrames` and matching controller, subscription and grade images are required before enabling the new agent protocol. Keep product approval separate from deployment.
3. Create the campaign paused. Select **Research** on its dashboard card to add hypotheses, human guidance and investigations. Priorities range from −1000 to 1000. A direction can be paused while queued. The campaign pause control prevents new dispatch and drains submitted work. An operator must explicitly approve a start. Nothing written to the graph authorizes dispatch.
4. Inspect progress by opening a record, navigating its incident links and reading the original receipt. Review independent measurements separately from worker reports. Use the campaign controls to stop, or review the next allowance before approving further work. Production promotion still requires a separate reviewed PR.

## Coordination protocol

The native turn takes a projected workspace and a prose objective. It may use
shell tools, iterate on tests, or produce only a report. The launcher collects
the final workspace delta and bounded command history. Keep build products in
the temporary scratch area. Only regular files within reviewed scope can
be candidates. The optional coordination file is separate from source files.

For example, inside a campaign where node 12 is an earlier finding and 19 is
an experimental implementation, a director can write this `.arc-actions.json`:

```json
[
  {"kind":"hypothesis","title":"Setup dominates","body":"Setup may cost more than the work saved."},
  {"kind":"investigation","title":"Separate setup from steady state","body":"Measure both phases independently.",
   "lineage":19,"priority":5,"reason":"Resolve a conflict before scaling up.",
   "links":[{"relation":"motivated_by","target":12}]},
  {"kind":"recall","query":"setup cost"}
]
```

Use existing campaign IDs as link targets. Relations and kinds are extensible.
A `depends_on` link to another investigation defers selection until completion.
An explicit `replicates` ID permits intentional repetition of a prior question.
The fingerprint normalizes case and whitespace, without inferring semantic
equivalence. `exhaust` with a target and reason in `body` retires a queued
direction. `conclude` with a body recommends stopping and closes this allowance.
Use a `combine` array of implementation IDs to join disjoint changes against the same base. Conflicts create a constraint and retain both parents. The director can propose multiple directions per invocation. Priority and queue
age break ties without an imposed exploration ratio. Worker proposals join
the same queue. Recording a proposal cannot mark it verified.

A recall request can ask for a query or a numeric node with optional artifact
projection. Results arrive in a subsequent packet. Use the returned cursor
or text offset to continue. An index of 24-record batches preserves IDs and
confidence alongside summaries. Raw grader evidence and private logs stay
out of agent context. The human interface uses campaign-scoped artifact IDs.
Preserve contradictory records by linking corrections and superseding claims.
Summary text retains the author's trust level.

## Execution limits and failure semantics

One credential slot remains serialized. With `overlap_evaluation: true`, a
submitted evaluator with a recorded UID frees the planning lane. Trial counts
include pending work and the global controller capacity still applies. A
stale comparison cannot supersede a newer accepted tip. Rebase an older
experimental delta explicitly before continuing it against a changed base.
Turn receipts and graph records commit together. A missing token receipt
blocks further dispatch, including after restart. Check the controller ledger
and provider journal before any recovery decision. Never replay a provider
call based solely on absence of its Job.

The campaign timeout defaults to 300 seconds and can be reviewed up to one
day. Kubernetes bounds an encoded request to 120,000 characters. Agent input
supports compression, with a 12 MiB decompression ceiling. Both the grader and agent must decode a single bounded argument. Large projections must be narrowed
before enrollment. Agent output is limited to 2 MiB and 128 coordination
proposals are applied per transaction. The original receipt preserves the
batch. The last 64 tool records include bounded output excerpts. A digest in
the termination message binds larger payloads to the correct Pod log.
Losing the payload fails the turn while retaining known usage. Treat the
dedicated namespace and access to its logs as sensitive.

Token accounting uses the provider receipt. Admission reserves capacity but
cannot stop an individual CLI call mid-generation on a token boundary.
Compute samples cover launcher child CPU time and elapsed invocation time,
plus CPU measurements supplied by reviewed evaluators. Missing samples are
unknown. These totals exclude scheduling, storage and GPU utilization.
Dashboard samples are not infrastructure billing.

## Migration

Apply the transactional schema under the existing advisory lock. Existing
work, history, approval revisions, budget, receipts and evidence remain in
place. The new planning-lane index replaces the old campaign-wide active
index. No historical result is reclassified as a verified graph claim.
Old reports remain accessible by receipt digest. Do not run the old migrator
while overlapping evaluations exist. A rollback requires drained Jobs,
compatible old policy and image pins and a verified backup. See
[legacy contracts](legacy-contracts.md) for separate SQLite adapters.

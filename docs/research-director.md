# Research director

## Concurrent investigations

The mastermind sets direction. It can delegate several investigations in one
turn, return, then review new evidence while a worker is still running. Each
campaign has one logical mastermind, at most one active analist and independent
worker claims. The controller makes no inference calls to select work. It
orders eligible campaigns by their last admission and ready investigations by
priority, then age. Operator guidance takes precedence. A waiting worker gets
a chance between successive evidence reviews.

Choose **Auto**, **1** or **2** in New Campaign or Configure. Auto follows the
shared profile. Two simultaneous turns require mounted workspaces, matching
subscription images and a profile configured for two slots. A lower deployment
limit restricts new starts while existing Jobs drain. One slot uses the same
queue, evidence and wake rules. A grade releases the inference reservation.
Evaluator capacity and approved overlap policy still apply.

Each claim names an immutable investigation and starting revision. A queued
worker can use a collected planning handoff from the same campaign, approval
and source revisions, including after the original volumes have been removed.
ARC checks the archived manifest and issues a fresh workspace. An immediate
single handoff can retain the planning operation and has a separate worker
receipt. Each additional assignment owns a separate operation. Grades stay
attached to the operation that produced their candidate.

The controller reserves one turn under the campaign lock. Available tokens
equal the lower of budget and ceiling less settled usage, research holds and
chat holds. The start check still allows for an initial planning and worker
pair. An already running campaign can spend its last single-turn allowance
on a review or a ready worker. A reservation is an admission estimate. ARC
records actual usage once, processes verified results even above the estimate
and holds uncertain charges for review.

### Review and cancellation

Ordinary tool calls and progress reports do not buy a planning turn. The
controller checks the stored policy and current dependencies at admission.
It advances the graph cursor in the reservation transaction. Events that
arrive during a review remain eligible for the next review. An idle campaign
can review previously suppressed results once. An unchanged queue stays asleep.
An explicit conclusion stops new claims and drains outstanding work.

Withdraw a redundant queued item or request cancellation of its active owner.
Before dispatch intent, ARC can prove that no Job started. After intent, it
reconciles the original Job, retains the receipt and prevents publication.
A committed publication intent is already past the cancellation boundary.

When two candidates pass from the same base, only one can advance the leased
research tip. The other result remains attached to its original base. For an
explicit integration, the worker reads retained changes onto a clean current
snapshot and submits a fresh patch. The original verdict never transfers.
See the [campaign tool contract](projects.md#asynchronous-investigations).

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
tree. Prose is unrestricted by a response schema. Role-scoped MCP tools carry graph additions, investigation priorities and lineage references.
Consolidation summaries point back to the original evidence. Reviewable policy
bounds resource use. Operator controls do not grant campaign approval.

Reconcile immediate graph writes and receipt-dependent proposals separately. Reconcile by operation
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
2. For a product, follow [campaign onboarding](campaign-onboarding.md). Review the project package, protected evaluator, paths, images, model and token budget together. Pause and drain the previous version first. The Helm flag `subscriptionLogFrames` and matching controller, subscription and grade images are required before enabling the new agent protocol. Keep product approval separate from deployment.
3. Create the campaign paused. Select **Research** on its dashboard card to add hypotheses, human guidance and investigations. Priorities range from −1000 to 1000. A direction can be paused while queued. The campaign pause control prevents new dispatch and drains submitted work. An operator must explicitly approve a start. Nothing written to the graph authorizes dispatch.
4. Inspect progress by opening a record, navigating its incident links and reading the original receipt. Review independent measurements separately from worker reports. Use the campaign controls to stop, or review the next allowance before approving further work. Production promotion still requires a separate reviewed PR.

## Coordination protocol

Each mounted agent starts a required stdio server. Its tools operate within
one authenticated turn. The director can call `research.search` for “setup
cost”, follow `research.get_related` to a prior experiment, then call
`investigations.create` during the same invocation. Example arguments for
that final call follow.

```json
{
  "request_id": "separate-setup-1",
  "title": "Separate setup from steady state",
  "body": "Measure both phases independently.",
  "lineage": 19,
  "priority": 5,
  "links": [{"relation": "motivated_by", "target": 12}]
}
```

Use `depends_on` for prerequisites, `replicates` for intentional repetition
and `combine` for compatible implementation IDs. A worker can propose a
linked follow-up. The director queues work and uses the revision from
`investigations.list` to reprioritise or exhaust a queued item.

Research records and queue writes commit during the turn and survive later
failure. Retry an uncertain write with the same request ID and arguments.
Input citations, upstream recommendations and conclusions remain pending
until a successful receipt. The launcher still collects prose and source
changes. See [supporting files](projects.md#research-tools-and-supporting-files).

The tool budget is 128 calls and 1 MiB of results per turn, with a 32 KiB
ceiling per result. Use continuation fields for additional pages. Evaluation
comparisons provide verdicts and provenance differences. They never expose
raw grader evidence or infer workload equivalence. The latest campaign summary
is limited to 2,500 characters. Earlier summaries remain searchable.

### Release checks for MCP

1. Pause and drain all campaigns on the prior revision. Reconcile uncertain
   attempts, back up PostgreSQL and the Git store, and rehearse migration on a
   copy. Migration refuses incompatible in-flight work. Historical receipts
   remain readable. There is no file coordination fallback.
2. Pin controller, subscription and transfer images together. Use mounted-v1.
   Before starting Codex, the launcher compares the controller's tool catalog
   fingerprint with its local copy. A mismatch stops the turn. Update both
   images together when changing tool schemas, descriptions or role access.
   Provision `arc-tools-tls` in the controller namespace with `tls.crt`,
   `tls.key` and `ca.crt` for `arc-tools.<controller-namespace>.svc`. Restart
   on certificate rotation after draining. The private TLS service on 8446
   accepts a capability bound to the submitted Job UID, approved campaign,
   role, attempt and expiry. Treat sealed requests and backup copies as private.
3. Verify a synthetic agent can use the pinned client while its sandbox
   cannot read `/input/tree/request.json`, the profile or output claim, or
   open external sockets. Test pause, expiry, failed uploads, interrupted
   receipts and retries. Confirm no source changes outside scope reach grading.
4. Review each campaign binding before any separate resume approval. If
   checks fail, leave campaigns paused and preserve tool records and receipts.
   Never repeat a paid turn to recreate a missing response.

## Execution limits and failure semantics

A submitted evaluation or measurement with a recorded Job UID frees its
planning slot for independent work. Agent concurrency, repository ownership
and dependency checks still apply. Trial counts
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

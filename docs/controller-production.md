# Kubernetes controller operations

Each active workspace runs a scheduler and dashboard backed by its own PostgreSQL state. The HTTPS router authenticates the user and binds requests to the assigned workspace. Keep controller ingress restricted. Verify that direct access and forged forwarding headers fail.

See [campaign onboarding](campaign-onboarding.md) for new projects, package changes and first-run approval. The [delivery plan](controller-plan.md) records the intended guarantees. The [validation checklist](controller-validation.md) includes tests that still require a maintenance window or live approval. The [staging guide](controller-staging.md) is historical.

## Release and recovery

The private fleet workflow checks trusted ARC main every fifteen minutes and can also run on demand. It tests a clean archive, builds pinned controller, subscription, transfer, shared checks, router, provisioner and publisher images, and checks component identity against the same source revision. Infrastructure changes on config main go through GitOps. Keep credentials and release privileges off public pull request runners.

Before promotion, verify current main, deployed pins, idle jobs and campaign accounting. Waiting or active chat, unresolved research, uncollected deliveries and unmatched reservations prevent rollout. An old chat with unknown cost retains its full reservation. Keep the ledger, original evidence and credentials intact. Never infer a zero charge from missing telemetry.

The workflow updates one fleet Application in the private configuration repository. [ARC deployment charts](../deploy/README.md) render management, routing and all controller stacks from the same revision. Check the release summary for deployed digests and the number of active and suspended workspaces. A suspended instance takes the desired pins with zero replicas. A failed convergence check requires investigation before reporting success. Preserve the last verified manifest and confirm schema compatibility before rollback.

The controller acquires a PostgreSQL advisory lock and generation. After replacement it observes pending operations using their stored Job specifications. New reservations use the current framework. The old operation keeps its original package, model, policy, evaluator and approved revision. For agent image changes, drain outstanding turns before changing admission. Preserve credential journals across restarts. A missing Job, mismatched UID, ambiguous push or missing usage blocks automatic replay.

The [research director](research-director.md) supports multi-file candidates. Each evaluator can restrict its accepted grammar further. Each investigation starts from approved files on the research head or a retained experimental delta. Workers can report findings without a patch. A changed candidate is evaluated as a whole. A passing result can advance the research branch by one verified child of the original tip. Publication uses a Git lease. Failed and measured results leave the branch unchanged. Use the [research integration workflow](research-integration.md) for wider integration and promotion.

The subscription Job uses the dedicated login, a pinned CLI and a file lock. Native shell commands use Bubblewrap. The outer agent container needs user namespaces, unmasked procfs and scoped seccomp and AppArmor exceptions. Admission checks the workload. Egress is limited to cluster DNS and an HTTPS tunnel for the approved provider hosts. Repository credentials stay outside agent and evaluator jobs. Evaluation Jobs have neither network access nor a login. Database containers use the enforced runtime profile.

## Dashboard model catalog

Release the controller and subscription runtime together with admission for
`models-v1` under the same confined profile as `refresh-v1`. Opening a
subscription editor sends an origin-checked `POST /models` with an empty
JSON object. On a cache miss the scheduler starts one bounded lookup Job
when the subscription is idle. New reservations wait while it owns the profile.
The launcher calls Codex `model/list` without starting a turn or requesting
token renewal. Only validated model IDs and a Job binding leave the runtime.

The cache is shared across editors for 15 minutes per image. Busy or failed
lookups return an empty list for 30 seconds. Reopen the editor after the
runtime is idle. The saved value and subscription default remain available.
Check the reviewed model and effort before changing a campaign. Resource
validation and approval still enforce the reviewed policy.

## Evidence and limitations

- An approved two-turn synthetic trial in a separate schema completed in Kubernetes with 22,693 reported tokens, one isolated evaluation and a disposable research branch update. An earlier attempt without a verifiable receipt remains permanently unknown. Operator approval released that synthetic reservation. No product ledger was charged.
- The production import reconciled two paused histories, 906 historical rows and 572 artifact checksums. A production dump restored into an isolated database with the same counts and balances.
- Product evaluator checks ran separately with fixed edits, without campaign inference. A positive CLI edit passed, a paired smoke measurement stayed measurement-only and both graders rejected out-of-scope edits.
- Provider renewal through actual expiry remains unverified. See the [single-trial record](qualification-2026-12-22.md) for product results. Do not infer eligibility from a healthy deployment. A login failure must block the affected work. No API fallback is configured.
- The subscription CLI can exceed its per-turn reservation. Receipts settle actual spend. An unknown receipt is never zero. Back up the profile separately from the database using protected operator storage. Never place login data in repository files or dashboard evidence.
- Retain release, policy, database, Git refs and evidence together. Back up after each review and release. Verify restores outside the live namespace. The staging database was retired after a verified restore. Keep the archived dump offline and never attach a second scheduler to restored state.

### Workspace migration

Production uses [mounted workspaces](projects.md#mounted-workspace-v1).
The controller sends a manifest digest to each role. Source and artifacts
travel over authenticated transfer to separate input and output volumes.
Keep legacy inline images out of mounted campaigns. Each product received individual approval for one trial only.
Further dispatch requires fresh approval.

### Enabling mounted transport

Every coordinator requires mounted workspace storage and pinned subscription,
transfer and checks images. Drain active operations before changing admission
or images. Keep the original release available for reconciliation.
An absent or replaced Job after dispatch intent needs investigation.
Never issue another paid turn to recover its result.

The controller verifies immutable inputs and transfers them over mutually
authenticated TLS to a tokenless preparation Job. The role sees read-only
`/input` and private `/work`. Mastermind supporting files go directly under
`/handoff` (64 files, 4 MiB total). The worker sees verified copies under
`/input/tree/artifacts`. The controller reconstitutes the grade request from
the original snapshot and scoped changes. Each output claim is collected
read-only by a separate trusted Job. Keep credentials and raw outputs out
of logs. Only digests and sizes travel in the termination message.

Set `workspace_bytes` between 1024 and 33554432 and `workspace_seconds`
between 3600 and 604800 in the reviewed policy. Defaults are 32 MiB and 48
hours. Allow enough time for queueing, the role deadline, and collection.
The limits bound admitted input and retention. Local-path capacity is not a
filesystem quota. Run `python3 -m arc_lab.controller workspaces` in the
controller environment for the dry run. Review unknown work and orphan claims.
Adding `--apply` retires only expired verified copies of terminal work.
Repeat to reconcile asynchronous storage deletion. Never remove protection
finalizers. The evidence index counts logical references, including shared
bytes. Database evidence remains available after claim deletion.

### Candidate evaluator resource controls

Production has the mounted controller and admission policies. A campaign policy can include `resources`
with `cpu_milli` (50–4000), `memory_mib` (96–8192), `scratch_mib` (16–8192
per scratch volume), `deadline` (1–7200 seconds) and `concurrency` (1).
CPU defaults are 4000, 8192, 8192, 7200 and 1 respectively. GPU grading
requires `gpu_count` of 1, a reviewed `vram_mib` estimate of 1–10746, a
deadline of at most 300 seconds and a priority of low, normal or high.
Longer GPU work is rejected. Only the controller submits experiments.
Production enables `grmEnabled` for reviewed images. Verify the transfer identity,
shared namespace admission and evaluator socket filter after any change. GRM releases the
suspended Job. The launcher and worker never receive Kubernetes credentials.

Inspect a proposed override without saving it in the controller environment.

```sh
python -m arc_lab.controller resources NAME --request '{"cpu_milli":500}'
```

Pause and drain before editing. The dashboard accepts a JSON object of
overrides for CPU, memory, scratch, deadline or priority. Omitted values use
the reviewed defaults. An edit clears approval. A new device, concurrency
change or VRAM estimate needs a policy review. The CLI and browser use the same hard-limit check. The scheduler reads only
the named evaluator or GRM quota. Unsupported units or stale status fail the
check. The CLI reports observed usage separately. Kubernetes admission can
still reject requests when capacity is exhausted.

The dashboard reports the last recorded metered turn and provider error
category. A past receipt cannot establish that the current login is valid.
A missing receipt blocks the subscription even when a provider error suggests
an expired login or rate limit. Preserve the pending operation and investigate
its original journal before any new inference. Never use an API key as fallback.

### Recovery across mounted controller versions

Before upgrading, drain active work and verify no reservations or
dispatches remain. Keep the previous images and admission rules available for
operations already submitted. A replacement controller opens the original
sealed request and verifies its operation, role, manifest and recorded Job UID.
It must never reconstruct a pending prompt from the new version's defaults.

A result durably collected before interruption can settle after workspace
expiry. ARC checks the recorded digest and result contract again. Expiry still
prevents fresh use of the workspace. Compare the original operation's receipt,
reservation and campaign ledger before permitting more work. A pause stays in
force during settlement. If identity or usage cannot be verified, preserve the
journal and block new inference pending operator reconciliation.

### Session recovery

Leave routine session renewal to Codex. There is no timer that spends tokens
to test a login. After a settled turn reports expired credentials,
the leader silently queues one refresh for that observation. A restart
recovers its original Job. The dashboard offers **Refresh existing session**
for a failed login check or after that automatic attempt is unavailable
and its cooldown has elapsed.
An unresolved charge takes priority. Investigate the original operation first.

The button submits the observation timestamp and a unique request ID.
The leader records the request in `arc_refresh` before submitting one pinned
Job with no product mounts. The existing profile lock protects the CLI.
The runtime checks local login and, if present, asks the Codex app server for
`account/read` with `refreshToken` enabled. It never starts a conversation,
pairs a new account or returns account details. Detection after this request
does not prove token rotation or inference availability.

After a lost response, observe the recorded Job. Repeated requests for that
observation are suppressed while pending, after account detection or when
re-enrollment is necessary. An unavailable result allows a manual retry after
five minutes. A pending journal requires operator review. Keep campaigns
paused until their existing approval and allowance checks pass. Drain
`queued` and `submitted` refresh records before rolling back to a version
without this table. The approved existing-session refresh on 22 December returned account detection
with empty logs. Recovery from an actual expired session remains unverified.

### Inspecting research

The Research page shows import counts separately from the controller graph.
An unconfigured import has no reviewed objective and can have an empty graph.
Do not infer that its original records are missing. A finding can link to
the same trial's evaluation, implementation and citations even when the
records are on different pages. Related evidence alone does not establish
that a finding was confirmed.

Git review links to the last observed comparisons when available. The
research branch and open draft searches show current GitHub state and
require the operator's GitHub access. Open drafts include all repository
drafts. Following a link never approves, publishes or integrates changes.
Trials are ordered by creation time and operation ID. Trial and operator
history use independent cursors.

### Batch recovery and rollback

See the [independent seed contract](projects.md#independent-gpu-seed-batches).
Trials without batches use workspace part zero. Batch-enabled operations
require director version two. A pre-batch controller refuses an in-flight
version-two reservation at startup. Before rollback drain active batches,
pause affected campaigns and remove their batch policies. Keep the new
workspace and event keys. Never collapse multiple parts into one legacy row.
Use the batch-aware controller for archive and retention work on these
records. No product policy has enabled batching. Qualify the selected
evaluator and its actual GPU deadline before activation.

### Reviewing historical allowances

Use `review-allowance` only for an owner-authorized change to the general
ceiling of a paused, unused import with exactly one documented waiver. Supply
the campaign name and `--source`, `--revision`, `--spent`, `--operation`,
`--ceiling` and `--evidence`. Check the archived waiver, repair
restrictions, original totals and new cumulative ceiling with the owner first.
The evidence argument is the SHA-256 of the private decision record.

The command compares the frozen report with the source digest, the ledger
with known spend, and the indexed waiver with the original SQLite row. It
requires the exact operation and original campaign. The original unknown
receipt and its null charge remain visible. A later unknown blocks work.
The new ceiling cannot exceed the original or current budget. This operation
does not remove blockers, change the original report or grant permission to
start. Inspect the audit entry and recheck each finding independently.

The Research page groups metered controller turns, unknown charges,
evaluations and accepted commits by UTC date for seven days, including
today. The series uses settlement timestamps. Lifetime usage includes the
frozen import. An empty daily series cannot establish historical zero spend.


### Verified turns above their reservation

ARC settles actual input plus output once and releases the reservation.
Cached input is already included. A finished turn can record a conclusion,
hand off an affordable task or submit a patch for grading. If the total
budget is exhausted, no new paid turn starts. A verified provider failure
still follows failure handling. Uncertain usage keeps its hold.

Admission requires a positive unreserved balance. Research and chat share
one campaign ledger. ARC raises low initial estimates using recent verified
usage for each role. It checks the hold at worker assignment, preparation
and final dispatch. A completed turn can spend more than the hold. ARC
records the full charge even when this leaves a negative balance.

### Historical blocks from earlier releases

At startup ARC checks for paused campaigns blocked solely by an old
planner overrun. It verifies the original mounted result, Job identity,
usage entry, approval and conclusion before recording completion. This
transition leaves the campaign paused. Look for `reconcile-conclusion`
in operator history. It never posts a Job or publishes a commit.

A finished turn can exceed its reservation. Keep the receipt and actual
charge. Inspect the original approval and back up the database before
recovery. Never retry the turn. Leave unresolved usage, failed provider
calls and changed refs blocked. An exhausted allowance blocks inference.

For one mounted trial on the original release, preview the next step
inside the controller with the reviewed policy digest and investigation ID.

```sh
python -m arc_lab.controller.saved_plan "$campaign" --revision "$revision" \
  --operation "$operation" --policy "$digest" --node "$investigation" \
  --reserve "$tokens"
```

The preview rolls back. After confirming authorization, repeat with
`--apply`. A positive reservation dispatches the original plan to one
worker. Obtain approval for the changed reservation first. Zero permits
only grading an already returned patch. When actual usage exceeded the
effective allowance, supply `--acknowledge-overrun N` on preview and apply,
where N is the exact excess in tokens. Use this only for already approved
evaluation and publication. Both receipts must be settled. If the original
planner also exceeded its reservation, the worker allowance must match the
audited recovery and have fit the balance before dispatch. The extra usage
stays charged. This action grants no new tokens or inference attempts.
The command checks mounted results against their Job identities and
charges, locks the campaign and work, and records the transition in the
audit log. Confirm the same operation completes. A positive balance can fund subsequent turns. Verify the
evidence and both remote refs. Do not replay a paid turn to recreate its receipt.

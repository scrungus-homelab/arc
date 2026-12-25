# ARC production roadmap

**Status — in progress, 22 December 2026.** Production uses mounted workspaces. The CPU and GPU synthetic checks passed. Both product trials finished and automatically paused. See the [qualification record](qualification-2026-12-22.md). This is the implementation backlog following the [single-controller rollout](controller-plan.md). The [operations guide](controller-production.md) describes what runs today. This plan grants no permission to start a campaign, spend tokens, change an allowance, publish a product change or interrupt the shared host.

See the [dated qualification record](qualification-2026-12-22.md) for release pins, approved controls, rollback ownership and remaining checks.

## What success looks like

An operator can enroll a project, review its constraints, approve a bounded trial and see what it discovered at [arc.lab](https://arc.lab/). A mastermind can supply a worker with code, instructions and artifacts. The controller grades the resulting patch independently, preserves the evidence and publishes accepted work to the research branch. GRM controls GPU access. A framework release can replace the controller while research is underway without duplicating work or losing history.

### Starting point

- One production controller runs in Kubernetes with PostgreSQL, a private dashboard, repository-scoped GitHub App access and a subscription-backed Codex runtime. Argo CD applies pinned GitOps changes. Trusted builds publish release events. Homelab Actions updates changed digest pins.
- JEV and Dendrite have already been imported paused. Both have an accepted research branch. Preserve their existing identities, original package pins, evidence and ledgers. Neither has an approved active production policy. Planning stays outside scope.
- A two-turn synthetic subscription trial exercised planning, editing, grading and disposable Git publication. Separate checks exercised both product evaluators, synthetic upgrades and database restoration. At import neither product had run an autonomous production trial.
- The first implementation still embeds source in Job arguments, limits input to 90,000 bytes and uses a small termination message for results. Agent and evaluator resources are fixed. Product GPU diagnostics used a separate submission path.

### Ownership and sequencing

| Owner | Responsibilities |
| --- | --- |
| ARC | Controller, PostgreSQL migrations, workspace protocol, Git decisions, Job clients, receipts, dashboard, tests and release verification |
| Product repositories | Reviewed `.arc/` packages, task grammar, project instructions, datasets, evaluator images, benchmarks, acceptance criteria and import adapters |
| Homelab GitOps | Storage, service accounts, admission, isolation, quotas, image pins, private routing and Argo CD configuration |
| GRM | GPU capacity, contention, priority, release of suspended Jobs and supported checkpoint operations |

Keep project names and machine-specific defaults out of ARC code. Use synthetic fixtures in ARC tests. Begin dashboard read views and historical reconciliation alongside phase 1. Gate GPU and Git publication on verified workspace isolation. Rehearse manual promotion and automatic Argo reconciliation against disposable state before production. Complete phase 4 separately for each campaign.

For every checkbox, record the reviewed changes, test command or Job ID, expected and actual outcome, evidence location and unresolved risks. Keep private evidence outside Git. Update this document and the relevant operator guide in the same change as the feature. A skipped test leaves its gate open.

## Phase 1 — Research execution

### 1.1 Replace inline payloads with mounted workspaces

- [x] Trace `arc_lab/controller/live.py`, `live_jobs.py`, `session.py`, `runner/native/turn.py` and both product graders. Define a versioned manifest in [the project API](projects.md) before changing producers or consumers.
- [x] Give each operation a durable identity and each role its own attempt and workspace. Record campaign, parent, base and main SHAs, package and image pins, artifact paths, sizes, digests, access mode, byte limit and expiration. Pass only opaque identifiers and integrity metadata in Kubernetes objects. Keep private source, prompts, datasets, patches and results out of arguments, environment, annotations, events and logs.
- [x] Prototype a short-lived PVC per handoff with a trusted preparation and collection step. Separate Jobs cannot share a pod-local emptyDir. Verify storage class, ownership, user namespace support, read-only mounts, isolation and recovery on the actual node. If cross-namespace sharing is required, copy verified objects into a destination-local volume through a trusted transfer step. Never grant agents storage management or cluster credentials.
- [x] Persist allocation, preparation, sealing, consumption, collection and cleanup transitions in PostgreSQL. Reconcile by operation, claim UID and manifest digest after restart. Keep in-flight legacy work readable during migration. Block incompatible work before dispatch.

**22 December evidence.** The [transport trace](controller-production.md#workspace-migration)
and [v1 manifest](projects.md#mounted-workspace-v1) cover the existing readers.
The [storage rehearsal](controller-validation.md#mounted-workspace-rehearsal)
passed on Linux with PostgreSQL 16 and local-path storage. The 125-test suite
passed. A fresh coordinating process recovered each role from the database.
Mastermind Job `22583ec6` produced a binary handoff. Worker `09541aa8` and
independent reader `01a92116` returned the same manifest digest. Grader
`c79a760e` verified the candidate in a separate namespace. Marker and empty-log
checks passed. The [coordinator rehearsal](controller-validation.md#mounted-coordinator-rehearsal)
used Jobs `26533199`, `fa6b1885` and `75369cc4`. It recovered the leader
connection during consumption, verified a synthetic research commit, restored
the PostgreSQL dump byte for byte and retired the six claims after Job TTL.
The 171-test Linux run included dropped dispatch responses, corrupted results
and interrupted cleanup. The GitOps admission test covered valid and forbidden
Jobs, Pods and claims. Offline product controls rejected out-of-scope changes,
passed the permitted field edit and returned measurement-only on the CPU smoke
trial. The [mounted subscription qualification](controller-validation.md#mounted-subscription-qualification) passed both file checks after the prompt correction. The combined replacement rehearsal is recorded in phase 4.
The product adapters and GitOps changes require review and rollout.

**First deliverable.** Run a synthetic mastermind, worker and evaluator in separate Jobs with a source tree larger than the current limit and a binary artifact. Restart the controller between producer exit and consumer launch. Recover the original handoff with matching hashes and no repeated turn. Search rendered and observed Job and Pod objects, events and logs for a unique test marker.

### 1.2 Mastermind handoff and independent grading

- [x] Give the mastermind a read-only reviewed snapshot and a bounded writable handoff directory for instructions, datasets and supporting files. Treat its output as untrusted. After exit, validate paths, types, sizes and digests. Reject traversal, links, special files, unexpected paths and missing inputs.
- [x] Seal the approved handoff. Mount it read-only for the worker, with separate writable scratch and output. Start with one worker. Keep the manifest reusable so future workers can share a sealed input while retaining private output directories and budgets. Parallel scheduling is deferred.
- [x] Let the worker return a scoped patch and artifact references. Only the controller submits Jobs, reconstructs candidates and writes Git. Keep Codex subscription access in the trusted launcher and shield the profile from model tools.
- [x] Build a fresh grade workspace from the verified base and validated patch. Mount protected benchmarks and the reviewed evaluator independently. Exclude agent scratch, credentials, Git metadata and network access. Retain the verdict and underlying measurements. A measurement alone cannot advance a branch.

A real synthetic mastermind and worker used 45,637 metered subscription tokens.
Both files matched and the logs and metadata checks passed. The offline worker
citation tests check a valid file, traversal, missing input and denied journal
access. See the [worker citation contract](projects.md#mounted-workspace-v1).

**Pass when** a second reader sees identical sealed bytes, worker writes cannot change another role's inputs, a malicious patch cannot alter grading, and interrupted or corrupted transfers block acceptance.

### 1.3 Artifact lifecycle

- [x] Index artifacts by digest, campaign, operation, producer, type, size and retention policy. Separate disposable scratch from retained datasets, accepted patches, decisions, usage receipts, raw measurements and release evidence.
- [x] Record a durable verified copy before deleting a workspace. Protect active readers, unresolved operations and referenced evidence. Add configurable quotas, expiry, an orphan report and a dry-run cleanup command. Verify backup and restore of database references and artifact bytes together.

**Pass when** cleanup survives interruption, removes only expired unreferenced material and leaves a restored trial independently inspectable.

### 1.4 GPU execution and resource controls

- [x] Add reviewed CPU, memory, scratch, GPU count, VRAM estimate, priority, deadline and concurrency limits to campaign policy. Validate browser and CLI requests against policy and cluster quotas. Report requested and effective values. Keep CPU-only tasks on the existing isolated path.
- [x] Have the controller request GPU experiments through GRM. Codex planning and coding use the subscription. A local model benchmark is a separate experiment. Avoid nested Job submission from worker pods.
- [x] Use the existing managed Job contract in `gpu-batch`. Set label `gpu.homelab/managed=true`, annotations `gpu.homelab/vram-mib` and `gpu.homelab/priority`, and `spec.suspend=true`. Request one NVIDIA slot with the NVIDIA runtime, a pinned image, no service account token, no retries and bounded cleanup. Recheck the deployed contract before rollout. Current maximums are 300 seconds of execution and 3,600 seconds of cleanup TTL.
- [x] Scope RBAC and admission to ARC-owned workloads. Establish equivalent network and storage isolation in the shared namespace before sending project data. Only GRM may unsuspend. Reconcile GRM's permitted changes without treating them as template tampering. Record queued, running, draining and terminal states, wait time, Job UID, receipt and failure reason.
- [x] For work longer than the deadline, validate resumable chunks with preserved seeds and evidence, or obtain a reviewed GRM policy change. Reject unsupported workloads explicitly. Start with one ARC GPU experiment at a time.

**Development evidence, 22 December.** The [GRM checks](controller-validation.md#grm-qualification)
covered scheduling, cancellation and CUDA readback. The [resource controls](controller-production.md#candidate-evaluator-resource-controls)
and redacted subscription status passed the Linux suite with PostgreSQL (180 tests).
Live campaign GPU access remains disabled. The 193-test suite covered quota rejection and campaign edits. Live quota snapshots matched both namespaces. The [browser write rehearsal](controller-validation.md#browser-write-rehearsal) passed.
The [mounted CUDA run](controller-validation.md#mounted-cuda-and-cpu-overlap) passed. The [GPU restart checks](controller-validation.md#gpu-restart-checks) used simulated Job observations with PostgreSQL. A live GPU restart and multi-batch CUDA qualification remain outstanding. Only independent measurement batches are supported.

**Pass when** two contending synthetic requests queue and release under GRM, a queued cancellation consumes no GPU, a restart creates no duplicate, and an isolated CUDA comparison returns validated evidence. Test deadline, insufficient VRAM, missing Job and invalid priority. Verify CPU work continues while the GPU is busy.

## Phase 2 — Autonomous operation

### 2.1 Upstream changes and product promotion

- [x] Reuse [research integration](research-integration.md) in the production coordinator. Poll product main on resume and before planning. Persist observed, reviewed and integrated tips separately. Show pending changes, conflicts and package changes to the mastermind. Review package activation independently.
- [x] Support clean merge, scoped adaptation, metered conflict delegation and explicit deferral. Use the existing worker patch acceptance path. Keep deferred changes visible. Stop on rewritten history, missing evidence or a competing writer.
- [x] Maintain one writer and one persistent `arc/research` branch per product. Journal publication intent and reconcile the expected remote SHA after interruption. For promotion, rerun checks and benchmarks against current main, freeze a snapshot and open one evidence-linked draft PR. Provision narrowly scoped PR authorization separately from research branch access. Require human review for product main.

**Development evidence, 22 December.** The Linux suite passed 188 tests with
PostgreSQL. The coordinator tests exercised all four choices against disposable
Git remotes, rejected incorrect merge bytes, withheld a stale result and
recovered a lost publication response with one push. Repository tests covered
rewrites and package exclusion. See [scope limits](research-integration.md#kubernetes-coordinator-candidate).
No product branch was written. The [mounted promotion workflow](research-integration.md#promotion-of-a-paused-campaign)
was tested with disposable PostgreSQL and Git using
`python3 -m unittest discover -s tests -p test_mounted.py -k benchmark`.
The original Job survived a simulated lost response and leader change.
Stale main and smoke-only results did not qualify. A simulated GitHub
response loss yielded one draft request across retries. The dashboard
shows the recorded outcome and evidence. The [live credential check](qualification-2026-12-22.md#draft-pr-access) passed for both products.
A private synthetic repository passed the live draft test with one POST
and two lookup-only recoveries. Product benchmarks and draft publication
still require a current integrated baseline and separate authorization.

**Pass when** disposable remotes exercise all four choices, a changed upstream invalidates stale evidence, and interrupted publication or PR creation produces no duplicate commit or proposal.

### 2.2 Subscription health and recovery

- [x] Distinguish login required, provider unavailable, rate limited, expired session and unknown cost. Expose last verified health and next action. Preserve single-writer profile locking. Never fall back to API billing.
- [x] Let Codex renew the existing session silently. Show manual refresh only after a recorded authentication failure with settled usage. Keep account pairing outside the browser. Verify recovery against the real provider separately. Exclude credentials, codes and raw provider events from durable logs and audit records.
- [x] Reconcile the original operation, receipt and reservation before resuming. Only previously approved, still eligible work may continue. Preserve deliberate pauses and exhausted allowances. Keep ambiguous charges blocked until separately resolved.

The [subscription state tests](controller-validation.md#subscription-state)
passed with PostgreSQL on 22 December. Login initiation remains disabled on
the unauthenticated private dashboard. The [automatic recovery rehearsal](qualification-2026-12-22.md#automatic-recovery) combined an isolated settled expiry with the real provider, restart and duplicate suppression. Forced expiry was outside the test. No automatic retry of ambiguous usage
is permitted.

**Pass when** simulated expiry, interrupted login, concurrent arrivals, restart after provider completion and lost delivery cannot cause a second charge. Record a separately authorized real renewal test when available.

### 2.3 Framework delivery

Trusted publication triggers GitHub Actions on the homelab runner. Compare published digests with GitOps and live state. Repeated publications of the deployed images must leave the rollout unchanged. No registry polling.

- [x] Select the current trusted ARC main commit, run Linux and PostgreSQL tests, build affected images and publish immutable digests. Review the release SHA and digest changes against the current GitOps head. Refuse stale builds.
- [x] Render and dry-run manifests, verify schema compatibility and rehearse the update before promoting to production. Let Argo CD reconcile the GitOps commit. Check the running release, dashboard, database, campaign state and pending operations. Preserve approved package pins and budgets.
- [x] On failure, stop promotion and restore the previous compatible digest. Drain agent turns before replacing an admission pin unless both versions can coexist safely. Document recovery for incompatible migrations.

**Pass when** a framework change reaches a disposable deployment from reviewed digest pins, a failing build leaves the old release serving and the phase 4 rollback rehearsal succeeds.

## Phase 3 — Dashboard at arc.lab

Use the existing private HTTPS route and shared controller policy checks. Build read views first, then controls. Distinguish missing data from zero, stale observations from current state and synthetic evidence from live results.

| Work item | Operator outcome |
| --- | --- |
| 3.1 Fleet overview | See framework version, controller and database health, subscription status, active agents, queue age, campaign states and required actions. |
| 3.2 Campaign detail | Inspect objective, limits, accepted tip, current task, latest decision, next action and an ordered timeline. |
| 3.3 Research history | Read recorded planning decisions, concise rationales, worker tasks, patches, findings, rejected hypotheses and supporting evidence. |
| 3.4 Experiments | Compare baseline and candidate results by metric, seed, evaluator and environment. Separate smoke results from promotion evidence. Browse and download permitted artifacts with integrity metadata. |
| 3.5 Git | Inspect branch divergence, diffs, deferred changes, package review status and draft PRs. |
| 3.6 Usage and capacity | See token trends, reservations, unknown charges, effective ceilings, GPU estimates, GRM queue state and resource use. |
| 3.7 Controls | Create and configure paused campaigns, adjust approved resources and budgets, approve first runs, pause, resume, stop, request recovery of a failed session and review unresolved work. |

- [x] Implement 3.1–3.7 with paginated APIs, accessible navigation and links from findings to evidence. Show before and after values for sensitive changes. Enforce revision checks, idempotency, origin checks and audit reasons. Never expose secrets or claim individual attribution under network-only access.
- [ ] **Deferred in part by the owner.** Test from a tailnet browser, LAN client and unrelated pod. Exercise stale edits, duplicate submissions, cross-origin writes, unsafe downloads, restart persistence and unavailable dependencies.

The [operator handoff](controller-validation.md#operator-handoff-on-22-december) covers dashboard evidence. The separate physical LAN client check was deferred on 22 December. Retain the tailnet ingress restriction. A timeout from a different network does not establish the expected HTTP 403 from the ingress subnet.

**Pass when** an operator can explain a campaign's last week of progress, verify a result, identify a blocker and safely resolve an authorized action without querying PostgreSQL.

## Phase 4 — Production qualification

- [x] **JEV.** Reconcile the historical unknown receipt with its waiver, repair-specific allowance and incomplete or unbound journals. Verify research tip, external artifacts, field checks, offline builds and lookup benchmarks. Known spend exceeded the effective ceiling at import. Obtain a separate allowance decision before further inference.
- [x] **Dendrite.** Investigate the missing historical GPU attempt without resubmitting it. Retain unresolved status if proof is unavailable. The accepted branch transition is verified. Review objective, budget, thresholds, paired seeds and independent confirmation before autonomous trials.
- [x] **Both products.** Follow [campaign onboarding](campaign-onboarding.md). Verify dedicated keys, package and image digests, scope, protected inputs, positive and negative controls, backups and rollback ownership. Activate reviewed evaluator packages while paused. Preserve import reports. Never recreate campaigns to clear blockers.
- [x] **Upgrade rehearsal.** Follow the [validation matrix](controller-validation.md) with two disposable campaigns on the production execution path. Hold one evaluation in flight and one completed turn before settlement. Upgrade A to B through Argo, verify one writer, original execution identities, single settlement and subsequent planning on B. Repeat with paused, exhausted and incompatible campaigns. Roll back to A and compare Git refs, evidence and spend. Restore separately from off-node backup.
- [x] **Live canaries and synthetic upgrade.** Present each owner with the exact import report, objective, policy digest, models, budget, effective allowance, resource limits and proposed single trial. Obtain separate approval for each campaign. Verify actual receipts, evidence, Git state and pause at the trial limit. Use the owner-approved synthetic campaigns for the in-flight upgrade check. Require separate authorization before continuing product research.

The [first live trials](qualification-2026-12-22.md#first-live-trials)
verified one accepted patch and one rejection, matching usage receipts,
remote Git state and automatic pauses. Neither campaign has continuing
approval. The [synthetic upgrade and rollback](qualification-2026-12-22.md#in-flight-synthetic-upgrade) passed with the previous and current production releases.

The [release rehearsal](controller-validation.md#release-evidence-for-fab8494) passed
with two separate checks. Argo replaced Deployments during fixture Jobs.
The mounted coordinator test used separate processes with Kubernetes Jobs.
The [combined mounted Deployment rehearsal](controller-validation.md#combined-mounted-deployment-rehearsal) subsequently covered the settlement gap and rollback.

The [two-campaign coordinator test](controller-validation.md#two-campaign-coordinator-recovery)
passed with six mounted Jobs. It exercised a change of leadership within one
build. It does not qualify a production upgrade. Read-only import reconciliation
matched the waived receipt to the interrupted planner and found a rejected
worker with known usage. The missing GPU attempt still has no terminal proof.
An isolated restore of the off-node production dump on 22 December passed
the deployed, candidate and deployed schema scripts in sequence. Each step
preserved both paused campaign summaries, 906 history rows, zero active work
rows and 572 verified artifacts totaling 49,661,792 bytes. This check used no
scheduler and did not exercise a Deployment rollback. Detailed evidence stays in the private recovery archive. Both imports were paused during this rehearsal.

**Pass when** each campaign has its own signed-off evidence record. Report pending approvals or failed checks individually. A healthy deployment or a successful import alone cannot close this phase.

## Phase 5 — Cleanup and handoff

**2026-12-22 cleanup record.** The roadmap is on main. Closed review branches and duplicate local checkouts were archived. The Planning observer review and the synthetic installation remain active. An isolated staging restore reproduced both imports, 906 history rows and 572 artifact checksums. The hibernated staging database and its three namespaces were then retired. The four standalone test namespaces and their admission policies were retired after archiving completed runs. Optional test charts now own their submitter permissions. Production retains only its scheduler identity for dispatch. The mounted upgrade and rollback passed. Both product canaries have since finished and paused. Preserve the recovery archives through qualification.

**Inventory recheck, 22 December.** One canonical framework checkout remains.
The research director landed on main. The Planning observer draft and separately pinned synthetic installation are retained.
There are no matching host services, user services, or persistent Podman
containers on the execution host. The production controller has the two
dedicated repository mounts. The profile claim is in inference. Production
and synthetic database claims remain separate. No test namespace or disposable
database remains. The private checksums verified 16 legacy assets, six staging
assets and six repository archives. The inline reader and optional test charts
stay available for rollback until mounted qualification. No additional writers
or volumes were retired during this verification.

- [x] Inventory launchers, scripts, branches, credentials, namespaces, volumes and old execution paths. Verify ownership and replacement coverage. Keep recovery assets until the controller upgrade, rollback, restore and relevant product canary pass.
- [x] Retire superseded writers and redundant paths in reversible steps. Check staging retention before removing hibernated storage. Preserve unrelated projects and historical evidence. Obtain approval before irreversible deletion.
- [x] Update the project API, onboarding runbook, operator guide, release checklist, GitOps documentation and agent instructions. Verify intended changes are merged, account for remaining branches and local edits, and record tested rollback pins.
- [x] Publish a redacted sign-off with repository SHAs, running digests, test evidence, backup and restore results, outstanding risks and ownership. Confirm that another agent can onboard a synthetic campaign from the runbook alone.

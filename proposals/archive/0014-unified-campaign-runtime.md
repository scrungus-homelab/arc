# 0014 — One ARC runtime for every campaign

**2026-12-27** Closed against the [0017 runtime verification record](../0017-end-to-end-cleanup.md#isolated-runtime-upgrade-on-2026-12-27). The isolated rehearsal covered approved work, suspension, migration gates, rollback and restore. Live identity and research checks remain with their respective proposals. The original design and rollout record follow.

**Status** Done · **Recorded** 2026-12-27 · **Date** 2026-12-25 · **Baseline** [ARC ce99acc](https://github.com/scrungus-homelab/arc/tree/ce99acc67b3d4915172b8b02b8bdf29d7285aec1)

**Decision** Ship every validated change to ARC code and global configuration to every deployment and campaign automatically. Delete the execution modes and feature flags that allow different behaviour. Remove reservation overruns as a reason to fail a turn.

## Executive summary

At the original baseline, two campaigns on the same ARC commit can see different source files, recover differently from errors and require different steps to start. An imported campaign can give its planner a single file even when the repository contains everything it needs. A successful turn can then be marked failed because its usage exceeded an estimate.

Use one release, one campaign configuration model and one execution path. Apply them to existing and future campaigns, including imported, paused and suspended ones. Operators should never need to re-enrol a campaign, enable a feature or upgrade an instance by hand. A custom grader changes how ARC evaluates a candidate. It has no bearing on repository exploration, scheduling, recovery or access to current ARC features.

The main risk is changing the meaning of work already in progress. Finish or reconcile each issued operation under its recorded inputs, then use the current release for the next operation. Preserve user intent, spending history, tenant boundaries and the evidence needed to reproduce past results.

## Implementation tracker · 2026-12-25

[Current rollout](https://github.com/scrungus-homelab/config/actions/runs/51838359035) promoted ARC main `49ba76e` through config main `f462ad6`. All five instances, routing and management reported Synced and Healthy. Three active databases and all provider and controller images passed verification. The second promotion preserved all approval, spend, budget and held-token totals. All five campaigns remain paused.

Remaining verification includes an active approved campaign through an upgrade, cross-release treatment of shared checks digests, a real suspended instance returning and rollback after a failed live upgrade. The historical migration automatically resolved the proven conclusion. Other historical outcomes still need evidence-specific handling. No such outstanding research operation appeared in the running inventory. Toolchain activation belongs to [0015](0015-campaign-environments.md).

ARC `72fbd28` passed 440 Linux tests, CPU smoke, frontend checks and 11 browser cases. The [seven-component release](https://github.com/scrungus-homelab/config/actions/runs/51837640663) built from one trusted main revision and published configuration `f31fbcc`. The automatic workflow checks trusted main on a fifteen-minute schedule. The initial failed browser run stopped before promotion. A corrected test waits for the confirmation UI and matching response. The successful run was started manually through the same workflow.

The [config-only change](https://github.com/scrungus-homelab/config/commit/45d4bc9) removed obsolete chart settings. The live owner controller became healthy without those variables. Both suspended templates and all three active providers and controllers matched. The active schemas matched. The authenticated HTML route returned the expected 302 from the Mac. The new workspace, suspension and return checks used a synthetic Helm rendering. Failed promotion checks used fixtures and the actual pre-promotion test failure. No live failure injection, waking suspended users or live research was authorised by this validation.

The mounted-only release `c644fc9` removed the alternate launcher, argument compression, log-based result channel, dispatch switch and chat switch. The latest controller validates required images and uses the same mounted job protocol for every campaign. `e17a758` corrected pending-work SQL checks.

Correction to the earlier idle report. Three historical unknown chat receipts on one personal instance predated this rollout. Their unresolved reservations total 194,922 tokens. They own no active execution slot. The initial check treated empty PostgreSQL result rows as false. Config `146a3f7` checks explicit result columns, live deliveries and matching holds. Never release these reservations or replay those messages without authoritative evidence.

ARC `2d3a2d0` and config `72d5d0f` retired the recovery opt-in and unified queueing, receipt checks, transport backoff and metered failure handling. All five controllers converged, including the two suspended instances. All five campaigns remained paused. Validation covered 429 Linux tests, the CPU example, documentation, deployment tests and server dry runs.

Offline importer `66f048b` preserved distinct research bases and registered packages. On a fresh isolated restore, preview found three changes, apply made three and a repeat made zero. Campaign fields other than the new bindings, work, reviews, usage, graph, turns, upstream history and messages matched. The subsequent cutover replaced the original bindings.

ARC `4c0fe88` and config `9601101` deployed the common database grants, mounted scheduling and publication journal. Restored all five PostgreSQL backups in isolation, repeated migration, then applied three owner grants under lock. Repeat found zero. Protected records matched, all three accepted tips verified, both configured snapshots were readable and all five campaigns stayed paused. The two personal campaigns require checks and one owner campaign requires an objective and model. All five instances synced and healthy, including two suspended. No live research or product write.

ARC `1646b00` separates subscription release identity from campaign approval. Recovery still verifies the original operation. Linux passed 434 tests and the CPU example. The trusted builder rehearsed all three pinned images from a clean clone, including the 11 browser tests. Config `a24e730` enabled the private fifteen-minute main poll and fleet verifier. The [first automated promotion](https://github.com/scrungus-homelab/config/actions/runs/51834813844) reused the validated digests and pushed config `6e22cd7`. Three actual running image IDs and two suspended deployment templates matched. Five campaigns stayed paused. Config `144ffb8` replaced per-campaign chart policy remnants with an evaluator digest allowlist. Production rendered byte-for-byte identically.

The [first common release](https://github.com/scrungus-homelab/arc/commit/0c93d99d358166409da384edcaa1e497a734a286) was published and deployed through config `58b1623`. All five controller deployments were synced and healthy. Three were running and two remained suspended. The five campaigns in the running instances remained paused. No live inference ran.

Verified settlement, shared chat and research balances, positive-balance admission, estimates from recent usage and final dispatch checks are deployed. The restored database passed two migration runs with an identical usage ledger. The single verified historical conclusion completed in production without replay. Non-conclusion historical recovery still requires separate handling.

The dashboard now shows planning activity and excludes control events. Personal builds remain on review branches. The deployed planner fetched two files outside the edit grant at the original product revision. This verifies repository tools only. Toolchain provisioning, unified policy storage, removal of the remaining modes and automatic fleet promotion remain open.

Validation covered 425 Linux tests, the CPU smoke run, frontend checks, 11 browser tests, seven editor and sync checks and server-side dry runs. The [global feature rule](https://github.com/scrungus-homelab/arc/commit/9ff4ae9ff83e9991b64205913b1ff8f5f1cbc18e) is on main. CI checks for retired dashboard overrides and the historical overrun failure.

The follow-up release `4af2167` deployed through config `e374bc7` after 426 Linux tests. All five deployments converged. It added pinned source context and a shared Rust toolchain. Config `cb9cad8` extended verified image events to personal deployments. Automatic builds from main remain open. [0015](0015-campaign-environments.md) covers the toolchain replacement. The campaign-derived Cargo cache changes were shelved locally and never deployed.

| Order | Work | Verification |
| --- | --- | --- |
| 1 | Process verified results above their estimate in both current campaign types. Release known holds, retain unknown holds and record real failures separately. | Mounted planner conclusion, affordable handoff, worker grading after exhaustion, duplicate and conflicting receipt replay, provider failure, uncertain usage on restart. |
| 2 | Remove admission floors in `execution.minimum`, `scheduling.minimum`, `reserve_amount`, `live.admission` and `chat.reserve`. Use one calculation under the ledger lock. Update dashboard shortfall text. | Exercise one remaining token, fully held balance, concurrent chat and research, refunds, multiple slots and cancellation. Keep holds out of spend. |
| 3 | Recheck actual uncommitted balance at worker handoff, Job preparation and final dispatch in `live.py` and `dispatch.py`. Allow a smaller reservation when a sibling has settled above estimate. | Delay a prepared Job, settle a sibling, then check that dispatch respects the new balance without replaying either turn. |
| 4 | Reconcile pre-change failures from immutable receipts, usage, graph decisions and publication history. Treat a verified conclusion separately from an investigation awaiting a worker. | Run twice on a disposable historical snapshot. Show the exact proposed state transitions, including cases refused for missing evidence. No new charge, publication or automatic start. |
| 5 | Replace the split campaign model and deliver fleet-wide migration and deletion using the stages below. | Require the same behaviour for every migrated and freshly created instance. |

The inventory also found mode checks in server startup, enrolment, pairing, repository binding, MCP chat profiles, knowledge and publication requests. The original startup validator rejected combining installed policies and the shared checks image. Database grants replaced those policies during the cutover.

## What splits behaviour today

| Source at the baseline | Current effect | Replacement |
| --- | --- | --- |
| [execution.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/execution.py) | The presence of a GitHub binding, an installed policy and a checks image selects static, automatic or portable execution. | Resolve a single campaign record against the current global defaults. |
| [repository_tools.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/repository_tools.py) and [live.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/live.py) | Broader reads and automatic task workspaces depend on portable mode. A static path list limits what a planner can learn. | Separate readable repository content from writable task paths for every agent. |
| [control.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/control.py), [scheduling.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/scheduling.py) and [incidents.py](https://github.com/scrungus-homelab/arc/blob/ce99acc/arc_lab/controller/incidents.py) | Queueing, admission, approval, retries and recovery depend on deployment and campaign type. Both paths can reject a finished turn for exceeding its reservation. | One scheduler, accounting transaction and recovery policy. |
| [Deployment defaults](https://github.com/scrungus-homelab/arc/blob/ce99acc/deploy/stack/values.yaml) and infrastructure manifests | Independently maintained image pins, policies and environment switches allow drift. | A single production release manifest consumed by every deployment. |

The design replaces the independent production release and branch selection in [0006](../0006-multi-tenancy.md). Keep independent data, credentials, permissions and resource isolation. Apply self-service provisioning (0007), campaign chat [0009](../0009-campaign-conversation.md), recovery (0012) and agent environments (0013) consistently to the entire fleet. Development branches remain useful for testing. Production always follows main.

## Global release and configuration contract

1. A merge to ARC main or a change to shared configuration on infrastructure main triggers validation and automatic promotion. Run release checks before merge where possible. Build once per revision. Record both commits, the global configuration digest, schema version and immutable image digests for every component. Reject out-of-order promotions.
2. Publish one desired release through GitOps. Reconcile routing, management, provisioning, dashboards, controllers, providers, subscriptions, transfer jobs and shared evaluator infrastructure. Use a common ARC source revision for the runtime images. Reuse unchanged artifacts only with verified provenance. Remove separate owner and personal release choices, branch overrides and dashboard overrides that can replace production code.
3. Enumerate the full deployment inventory, including newly provisioned, offline and suspended instances. Automatically roll out to running instances. Update suspended instances' desired state immediately without waking them. A returning instance must upgrade and migrate before accepting traffic or dispatching work. A new instance starts on the current release.
4. Recompute effective settings for every campaign when global configuration changes. Do this even when there is no new image. Do not copy defaults into permanent campaign overrides. Record which values came from the release and which were explicitly set by the user.
5. Verify actual running digests, configuration and schema against the desired release. Show discrepancies, last successful reconciliation and the failing step in operator diagnostics. Retry automatically and alert on a failed rollout. A partial rollout cannot be reported as complete. Fence stale dispatchers during cutover.
6. A release never starts paused, stopped or unapproved work. Keep the run intent of active campaigns across upgrades. Drain when necessary, reconcile external effects, and continue automatically when safe. A new default alone must not invalidate an existing authorisation.

**What follows main.** ARC code, shared behaviour, configuration, migrations and scheduling defaults follow the latest validated release globally. A failed validation is a visible release failure. No deployment may stay indefinitely on a private version. The desired release stays current even when an instance is unavailable.

**What belongs to a campaign.** Store the objective, budget, repository identity, research ref, evaluation criteria, environment requirements, explicit resource limits and grants in the campaign database. Manage them through the same dashboard and API. Store secret references only. Keep project code, dependencies and grading logic in the owning project under its reviewed contract. Infrastructure supplies isolation, capacity and credentials.

**What stays reproducible.** Record the actual framework release, configuration digest, product commit, package and evaluator digest on each operation. Track product main separately from ARC main. Continue to inspect upstream changes before planning and on resume. A framework rollout must never silently run new privileged product code, overwrite accepted research, relax write access or change a benchmark midway through a comparison.

## Delete the modes

Remove all runtime decisions based on deployment class, campaign ancestry, account type, policy source or feature rollout. Inventory every use in the controller, API, UI, workers, provisioner, charts, release tooling and tests. Assign each branch a replacement and a deletion test. Renaming a switch or setting it permanently true leaves the migration incomplete.

- Delete `execution.automatic()`, `execution.portable()`, the associated policy fields, and every equivalent branch in chat, discovery, configuration, generation, scheduling, grading, recovery, publication and the dashboard.
- Retire `ARC_CAMPAIGNS` as a second source of behaviour. Import the meaningful settings once. Remove `ARC_PERSONAL_DISPATCH`, `ARC_RECOVERY` and equivalent Helm values. Validate required images such as `ARC_CHECKS_IMAGE` as dependencies. Missing configuration must produce a specific deployment error instead of silently selecting another implementation.
- Give every campaign the same repository discovery, chat, agent tools, workspace preparation, login renewal, queueing, concurrent execution, receipt reconciliation, retry policy and publication workflow. Use one start, pause, resume and stop contract. Retain explicit first-run authorisation, one writer per research ref and independent production promotion.
- Move all production execution to mounted workspaces. Remove inline dispatch, old scheduler lanes, alternate approval paths, old configuration readers and compatibility fallbacks after migration. Retain historical evidence in a canonical read-only representation. Keep any one-time import tools outside the running controller.
- Delete deployment opt-ins for shipped features. Keep real permissions and resource checks explicit. An unavailable GPU, missing repository grant or absent toolchain is a concrete condition with a remedy. It must never select a smaller feature set. Use the same runtime with synthetic inputs for tests.
- Require CI to reject removed flag names in production paths, forbidden chart overrides and new branches that select behaviour by owner, tenant, import status or evaluator kind. Verify behaviour with a shared test matrix as well as static checks.

## One repository and environment model

Every research role can list, search and read eligible content throughout the authorised repository at the operation's pinned revision. This includes planners, workers, analysts and campaign chat. Use bounded, paginated reads. Keep credentials, protected evaluation material and other tenants' data inaccessible. Record exclusions and distinguish a denied read from a missing file.

Select a task workspace automatically using the task, dependency manifests, relevant sources and tests. Allow additional read-only context on demand. Validate edits and published diffs independently against the authorised write set. A one-file patch must never imply a one-file view of the project.

Provision the project's declared development toolchain and dependencies for every role that needs to build or test. Verify readiness before spending tokens. Report a missing compiler, dependency or source mount with a concrete remedy. Preserve separate isolated grading against trusted inputs. Support simple checks and custom evaluators through the same grading interface. Keep protected tests outside agent workspaces.

### Autonomous environment setup

[0015 — Autonomous campaign environments](0015-campaign-environments.md)
owns tool provisioning, generation changes and removal of the global Rust
workaround. The fleet release supplies the trusted ARC runtime. Each
operation records its campaign environment separately. The acceptance
test starts with an empty repository and a cold cache.

## Reservations are estimates

Remove the post-turn reservation ceiling everywhere, including settlement, retries, cancellation, recovery and UI eligibility. Remove fixed two-turn start requirements and hard-coded per-mode minimums. A campaign with a positive available balance can fund its next turn. Reserve conservatively for concurrency and adapt estimates from observed usage.

- Lock the campaign ledger before admission. Available tokens equal the saved budget less settled usage and outstanding reservations across research and chat, each counted once. Cap a new reservation at the available amount. Wait if another turn holds the balance. Never promise the same tokens twice.
- On a verified receipt, settle the actual metered usage exactly once and release that operation's reservation in the same transaction. Cached input is a subset of input. Preserve the provider's accounting and show the breakdown. Record estimate error for tuning. Never fail, discard, rerun or require a waiver for a successful result solely because it exceeded its estimate.
- Process the actual outcome, including findings, conclusions, pending grades and accepted results. If the planner concluded, record completion. Otherwise continue when work and funds remain. Stop issuing metered work at exhaustion. Preserve overage and settle outstanding work. A top-up changes the total directly without a second allowance review.
- Metering may arrive only after a turn finishes. Enforce available provider-side limits where supported. Explain any unavoidable overrun. A failed call remains failed. Missing or contradictory receipts require reconciliation before another charge can be risked. Never treat an unknown charge as zero.
- Reconcile historical overrun blocks automatically from the original receipts, recorded decisions and downstream effects. Clear only a proven estimate-only blocker. Never repeat inference or publication. Preserve unrelated blockers, manual pauses and terminal stops. If evidence is insufficient, surface exactly what is missing.

**Synthetic regression.** A campaign has 300,000 tokens left and reserves 80,000 for planning. The planner finishes with 147,000 input tokens including 130,000 cached, and 1,000 output tokens. Settle 148,000 once, release 80,000 and show 152,000 remaining. A conclusion completes the campaign. A proposed investigation can proceed. Repeat with only 100,000 left and record 48,000 over budget while preserving the result. Replaying either receipt must change nothing.

## Operator experience

- Show a clear next action only for a real blocker. Keep resolved waivers, release details, estimate errors and automatic recovery in diagnostics. Distinguish a finished model turn, a failed operation and an unavailable evaluation artifact.
- Show live activity for planning, investigation, implementation and evaluation. Highlight the active role even before it has an investigation node. Keep approval, pause and other control records in operator history. Exclude them from the research topology. Preserve real disconnected research findings.
- Show the same configuration and recovery controls in every deployment, subject to the signed-in user's actual permissions. Surface the effective release and last applied configuration in diagnostics for troubleshooting.

## Migration, verification and deletion

| Stage | Deliverable | Evidence required |
| --- | --- | --- |
| 1. Inventory | Enumerate every deployment, campaign, override, flag, pending operation and external write. | Every existing setting maps to a global default, explicit campaign input, permission, dependency or deletion. No unclassified exceptions. |
| 2. Migrate | Create one idempotent schema migration and configuration importer. Resolve repository identity, grader, development environment, explicit settings and grants. | Run twice on disposable copies. Compare budgets, spend, approvals, accepted tips, pending work, receipts, research history and isolation before and after. Missing bindings produce a repair action. |
| 3. Unify | Route all campaigns through the common runtime. Replace reservation failure logic and reconcile existing records. | The same synthetic campaign behaves identically across owner and regular deployments, fresh and imported state, simple and custom grading. Inject crashes before and after settlement, duplicate receipts, unknown charges, concurrent chat, an interrupted publication and a manual pause. |
| 4. Roll out | Automate promotion and reconciliation from both main branches. | Exercise a code release, a configuration-only change, a suspended instance returning, a newly created instance and a failed upgrade. Verify zero unintended starts, repeated jobs, duplicate writers or lost evidence. |
| 5. Delete | Remove all old modes, feature flags, chart forks, fallback readers and obsolete operational instructions. | CI passes with no retired switches or alternate production dispatch paths. No manual per-campaign setup is needed after an upgrade. Publish the fleet verification report and update the operator and project contracts. |

Before cutover, back up the database, accepted Git store, evidence and ledger together. Rehearse restore on disposable state. Drain old operations and reconcile outstanding receipts and remote writes before changing schemas. Roll back a bad release fleet-wide to the last verified manifest and compatible schema. Preserve charges and remote changes made since the backup. If rollback cannot preserve them, fence dispatch and recover forward. Rollback must not depend on a permanent compatibility switch.

## Decision record and first independently testable change

**2026-12-25 · In progress.** Replace the split runtime globally. Permanent per-tenant pins and opt-in migrations would recreate the drift this proposal removes. The cost of a common release is a larger impact from a bad change, addressed by pre-merge validation, staged automated rollout, health checks and tested recovery.

The first release started with the settlement regression in the controller's disposable PostgreSQL suite. Feed a synthetic finished planner receipt above its reservation into the real settlement path. Verify the recorded conclusion, actual debit, released reservation and absence of a blocker. Replay after controller restart. Repeat with an exhausted campaign, an unknown receipt and a real provider failure. Keep repository access, grading and publication unchanged in this slice. Run no live research. Follow the [release checklist](../../docs/controller-validation.md) for subsequent rollout work.

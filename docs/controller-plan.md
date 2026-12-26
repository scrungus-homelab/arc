# One Kubernetes controller for ARC

Use the [production roadmap](production-roadmap.md) for remaining implementation work, acceptance tests and campaign approval gates.

**Status — [The production controller is deployed](controller-production.md). Both first live product runs remain gated.** This document authorizes no deployment, migration, provider call or budget change. Use the [validation plan](controller-validation.md) to decide when each stage is ready.

## Outcome

A single framework release advances every eligible campaign. After an upgrade, outstanding work keeps its original execution specification and the next planning cycle uses the new ARC revision. Paused, blocked and exhausted campaigns stay stopped. A restart requires no host launcher or manual reconstruction of a campaign.

The initial migration covers JEV and Dendrite only. Planning, its observer and its existing records remain untouched. All long-running components, inference sessions and experiment workloads run in Kubernetes. External Git and model providers remain external services.

## Ownership and topology

| Component | Responsibility |
| --- | --- |
| ARC controller | One replica owns scheduling, Git publication, approvals, reconciliation, the API and dashboard. One framework image serves every campaign. |
| PostgreSQL | A dedicated CloudNativePG database holds campaign state, decisions, operations, budgets, receipts, approvals, audit history and artifact references. |
| Artifact store | Start with persistent storage for verified Git objects, evidence and immutable inputs. Keep working directories disposable. Maintain a separate backup outside the node and prove restore before cutover. |
| Native Codex Jobs | Each mastermind or worker turn runs in one pod. The trusted CLI uses the subscription profile and runs shell commands through Bubblewrap inside that pod. It has no campaign scheduling authority. |
| Execution Jobs | Short-lived isolated CPU and GPU Jobs consume bounded snapshots and return artifacts. A trusted evaluator independently grades candidate outputs. |
| Product repositories | Reviewed project packages own objectives, task definitions, constraints, evaluators and project-specific import logic. ARC owns the continuous loop. |
| Infrastructure repository | Helm and Argo CD own images by digest, database resources, storage, scoped identities, policies, quotas, DNS, TLS and ingress. |

Extend the existing controller chart. It currently provisions identities and permissions. Inventory the allowed Job templates and service accounts before extending them. Limit each workload to the actions it needs. Keep provider credentials, Git write access, database access and controller tokens out of experiment containers. Transfer private source and results through operation-scoped storage. Exclude them from Job arguments and routine logs.

## Controller contract

1. Store desired state separately from observed activity. A campaign can be enabled while waiting for a GPU, or paused while an already dispatched experiment drains. Record a reason, last progress time and next action.
2. Use one active controller with a replacement rollout and a PostgreSQL ownership lock. Fence stale writers with an ownership generation checked on mutations. Stop dispatch on ownership loss. Enforce one publishing campaign per product repository.
3. Reconcile outstanding work before admitting new work. Use durable operation IDs and immutable input digests. Commit intent and budget reservation together before any external call. Reuse job identity on reconciliation. Compare recorded and actual Git refs before publication.
4. For a lost response, recover the original receipt or verify the external result. If delivery or cost remains ambiguous, block the affected operation for review. Never silently repeat a possibly charged inference, recreate a missing experiment or count the same result twice.
5. Schedule bounded turns fairly across campaigns. Configure separate planner, worker, CPU and GPU limits. Start with one concurrent GPU experiment. Release capacity on completion and expose queue age. A failed evaluator or exhausted allowance stops only its own campaign.
6. Poll product main on resume and before each planning cycle. Preserve the [existing acceptance and promotion rules](research-integration.md). A worker patch passes through the ordinary acceptance path. Production promotion creates a fixed-snapshot draft PR for human review.
7. Record the framework revision and image digest, approved package commit, evaluator identity, input commits, environment, model settings, operation ID and evidence hashes for each result. Framework updates leave package approvals and budgets unchanged.

## Delivery sequence

### 1. Establish the state boundary

Map the SQLite tables and filesystem assumptions in the bounded loop, accepted-tip journal, research controller, usage ledger and project packages. Introduce a storage interface and a PostgreSQL implementation with versioned migrations. Keep offline CLI fixtures working. Make the controller the sole owner of persistent state in cluster mode.

Extend the [project API](projects.md) with a versioned contract for bounded planning inputs, worker scope, evaluation and acceptance. Move orchestration out of project launchers. Run approved project logic behind a constrained interface. Candidate code executes only in isolated Jobs. Preserve standalone evaluation for replay. Reject incompatible packages with a visible reason.

**Exit** — compare old and new state transitions using deterministic fixtures. Repeat imports and schema upgrades without duplicate rows or lost receipts.

### 2. Build the controller and prove subscription access early

Implement the reconcile loop, fair queue, health checks, graceful draining and restart recovery. Use a fixture inference backend for automated tests. In parallel, prototype subscription enrollment, persistent session storage, renewal, revocation, usage receipts and recovery inside Kubernetes.

**Subscription only.** If the subscription cannot operate reliably in cluster, block live inference with a visible reason. No paid API fallback, host-side launcher or credentials in generated commands. Any live provider smoke needs a separately approved allowance and synthetic inputs.

#### Native Codex execution

1. The controller reserves one operation and one research slot per turn. Both slots use the same private Codex App Server protocol, each with a fresh thread and its own journal. Only the profile owner may renew credentials. Keep planning and worker inputs separate. Pass reviewed snapshots and a fixed permissions profile to a pinned CLI. Disable project instructions, external plugins and alternate providers. Keep the profile outside the workspace.
2. Use a dedicated agent namespace. Keep the [tested exceptions](controller-staging.md#offline-kubernetes-sandbox-probe) local to the CLI container. Pin the CLI, Bubblewrap and helper binaries in a read-only image. Verify the node's Bubblewrap policy and run the offline checks before permitting provider access. Reject incompatible nodes. Limit egress to provider access and necessary DNS. Apply fixed resource bounds, a deadline, no service account token and no automatic retries.
3. A single turn may use several sandboxed shell commands without creating Kubernetes Jobs for each one. Expose only the operation workspace for writes. Deny the profile to all model-accessible tools. Review additional tools independently. Return proposals or patches for controller validation. Keep experiments and independent grading in separate credential-free Jobs.
4. Persist the operation-bound usage receipt outside the disposable pod before releasing the lease. Capture usage on failed turns too. Reconcile the original Job UID, receipt and reservation after a restart. Block ambiguous usage and never replay the turn automatically. Keep raw provider events private.
5. Require admission controls for the exact agent template before granting Job creation rights in the agent namespace. Keep campaign starts disabled until renewal, recovery, tool isolation and project acceptance pass. No standalone inference service is planned.

**Exit** — pass the scheduler and recovery tests and demonstrate the approved subscription path before enabling live research.

### 3. Deploy a disposable environment through GitOps

Build versioned images from ARC, publish immutable digests and update the infrastructure repository. Deploy one controller, native Codex Job templates, PostgreSQL and storage into isolated staging. Reuse suitable quota and isolation policies. Add narrowly scoped CPU and GPU templates, result collection, backup and restore, readiness probes and metrics. Validate on actual hardware before migrating either project.

**Exit** — both synthetic campaigns make progress together across a controller upgrade. A complete restore succeeds with external dispatch disabled.

### 4. Deliver the first dashboard at https://arc.lab

Private CoreDNS resolves [arc.lab](https://arc.lab/) to the node's Tailscale address. Traefik serves the dashboard and API directly on HTTPS port 443 with the homelab certificate issuer. The tailnet Service uses local traffic policy to preserve client addresses for the ARC allowlist. NetworkPolicy restricts access to the controller to Traefik. See [deployment and validation](controller-staging.md) for rollout details.

Use Tailscale access in place of a separate ARC login for this release. Every admitted client can change campaigns and budgets. Verify the actual incoming identity or network path before enabling controls. Private DNS alone is insufficient. Deny direct LAN access, untrusted cluster clients and spoofed forwarded headers. If the shared ingress cannot enforce this, use a tailnet-only entry point or leave access disabled pending review.

Show desired and observed state, version, queued work, latest decision, branch, usage, unknown receipts, blockers and evidence. Support campaign creation, objective and model configuration, pause, resume, stop, resource limits, first-run approval and budget changes. Route CLI and browser actions through the same policy checks.

Require confirmation showing the previous and proposed values for budget changes and live starts. Reject stale edits, duplicate requests and cross-origin writes. Record the source, time, request ID and before/after values. Network-only access cannot establish a human identity for each action. Never expose credentials or raw provider sessions.

**Exit** — pass the network, browser and authorization tests, including controls on a paused campaign.

### 5. Import JEV and Dendrite separately

Freeze each old writer, inventory its actual revisions and make a consistent backup of databases, Git objects, evidence and launch settings. Rehearse on copies with provider access and Git writes disabled. Compare the import report to the source. Import each campaign **paused**. Repeating an import must preserve its identity and all existing history.

| Project | Required work before first live run |
| --- | --- |
| JEV | Preserve the accepted source and existing research branch, pending work, unknown usage, waivers, repair-specific allowances and effective ceiling. Verify offline Rust builds, ingest, lookups and field checks. Keep exhausted budgets blocked until explicitly amended. |
| Dendrite | Recover the accepted EXP-09 baseline, historical measurements and outstanding GPU submission. Verify the accepted branch against local and remote evidence. Record unresolved work without claiming success or resubmitting it. Agree on the branch transition before any push. Add autonomous planning and scoped worker trials behind a reviewed objective, protected evaluation inputs, acceptance thresholds and budget. A smoke measurement alone cannot advance research. |

Approve each first live run independently against its exact campaign configuration and import report. Start with a bounded trial. Verify receipts and the resulting Git state before allowing continuous cycles. Approval to start never increases an allowance. Later compatible framework upgrades resume eligible work automatically.

### 6. Cut over and retire legacy execution

Run the [release rehearsal](controller-validation.md) before enabling production dispatch. Record the deployed digest and demonstrate the two approved campaigns using that framework. Keep old launchers disabled and recoverable until restore and rollback have passed. Remove only superseded resources after verifying their ownership. Preserve research history, original evidence and unrelated campaigns.

## Rollback

Stop new admissions, fence the writer and inventory all pending effects. Retain the database and evidence. Roll back the GitOps image digest only if the previous release can read the current schema. Prefer additive migrations until the rollback window closes. Otherwise restore a verified matching backup in isolation, reconcile subsequent receipts, Jobs and Git refs, then obtain a cutover decision. Never run a legacy writer alongside the controller.

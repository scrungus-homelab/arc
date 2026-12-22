# Kubernetes controller operations

The shared deployment runs a single scheduler and dashboard. PostgreSQL owns dispatch, review, accounting and imported history. The private dashboard uses HTTPS on port 443. Private network membership grants control access. There is no separate login. Keep ingress restricted and verify that LAN access and forged forwarding headers fail.

See [campaign onboarding](campaign-onboarding.md) for new projects, package changes and first-run approval. The [delivery plan](controller-plan.md) records the intended guarantees. The [validation checklist](controller-validation.md) includes tests that still require a maintenance window or live approval. The [staging guide](controller-staging.md) is historical.

## Release and recovery

The GitOps repository pins the controller image digest and matching framework SHA. Build and test the controller on Linux from that commit. Update both pins together in the production values, render the chart and run a server-side dry run. Argo CD automatically applies merged GitOps changes. A framework push alone does not build or promote a release. Keep the previous image available until pending work drains. Never roll back to a fixture-only scheduler with live work outstanding.

The controller acquires a PostgreSQL advisory lock and generation. After replacement it observes pending operations using their stored Job specifications. New reservations use the current framework. The old operation keeps its original package, model, policy, evaluator and approved revision. For agent image changes, drain outstanding turns before changing admission. Preserve credential journals across restarts. A missing Job, mismatched UID, ambiguous push or missing usage blocks automatic replay.

A cycle reads main and the current research head. The planner gets the reviewed files and a bounded upstream diff, then chooses a path and adaptation or deferral. The worker proposes a single exact replacement. The controller validates scope and delegates independent grading. A passed result can advance the research branch by one verified child of the original tip. Publication uses a Git lease. Failed and measured results leave the branch unchanged. This path does not merge arbitrary upstream trees or create automatic main merges. Use the separate [research integration workflow](research-integration.md) for wider integration and promotion.

The subscription Job uses the dedicated login, a pinned CLI and a file lock. Native shell commands use Bubblewrap. The outer agent container needs user namespaces, unmasked procfs and scoped seccomp and AppArmor exceptions. Admission checks the workload. Egress is limited to cluster DNS and an HTTPS tunnel for the approved provider hosts. Only the controller has product SSH keys. Evaluation Jobs have neither network access nor a login. Database containers use the enforced runtime profile.

## Evidence and limitations

- An approved two-turn synthetic trial in a separate schema completed in Kubernetes with 22,693 reported tokens, one isolated evaluation and a disposable research branch update. An earlier attempt without a verifiable receipt remains permanently unknown. Operator approval released that synthetic reservation. No product ledger was charged.
- The production import reconciled two paused histories, 906 historical rows and 572 artifact checksums. A production dump restored into an isolated database with the same counts and balances.
- Product evaluator checks ran separately with fixed edits, without campaign inference. A positive CLI edit passed, a paired smoke measurement stayed measurement-only and both graders rejected out-of-scope edits.
- Provider renewal through expiry and the first live product cycles remain unverified. Do not infer eligibility from a healthy deployment. A login failure must block the affected work. No API fallback is configured.
- The subscription CLI can exceed its per-turn reservation. Receipts settle actual spend. An unknown receipt is never zero. Back up the profile separately from the database using protected operator storage. Never place login data in repository files or dashboard evidence.
- Retain release, policy, database, Git refs and evidence together. Back up after each review and release. Verify restores outside the live namespace. The staging database was retired after a verified restore. Keep the archived dump offline and never attach a second scheduler to restored state.

### Workspace migration

The current release still uses inline requests. In `live.py`, the snapshot and
plan feed `packet` or a grade request. `live_jobs.template` encodes a single
argument. The native turn launcher decodes it and calls `session.execute`, which
journals receipts on the subscription profile. Both current product grade
entrypoints decode the same argument and return a termination message. The
research-director preview also supports a log frame for larger outputs. Neither
channel is suitable for private file transfer. The [v1 contract](projects.md#mounted-workspace-v1)
requires separate input and output mounts. Keep product dispatch paused until
compatible images, admission, recovery and isolation pass together.

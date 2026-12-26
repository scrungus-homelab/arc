# Check a campaign upgrade

Subscription campaigns use one research policy. The controller derives it from the campaign, verified repository binding, reviewed evaluator grant or file checks, and pinned images. The same effective values feed admission, approval, scheduling, new work and the dashboard. **Research settings** shows a safe subset. Available slots and unreserved tokens can change during the run.

Every campaign gets knowledge, role-scoped research tools and [advisory measurements](projects.md#advisory-measurements). Independent work can continue once the controller records the submitted evaluator Job UID. Unresolved usage, pending dependencies, capacity, approval and publication checks still apply. Only the primary evaluator can qualify a change for research acceptance.

## Upgrade and recovery

1. Pause dispatch and reconcile outstanding Jobs and receipts before changing the director. Back up PostgreSQL, accepted Git state, artifacts and charges together. Run the rehearsal on an isolated restore first.
2. For a first-generation policy snapshot, rehearse the [offline import](campaign-recovery.md#rehearse-the-offline-grant-import). The importer reads the old format once. It discards the overlap switch and trial count. The campaign ledger remains authoritative for spending. Preserve explicit measurement and methodology ceilings, including zero.
3. Pin the checks evaluator for every stack. Use matching controller, subscription, checks and transfer builds. Verify the project evaluator separately if it supplies its own workload. Rebuild any synthetic lookup grader using the new evidence fields.
4. Run startup through migration 7 twice. The second startup should make no further policy changes. The migration removes the old overlap setting and invalidates existing subscription approvals because tool permissions changed. It pauses running and queued approvals, keeps stopped campaigns stopped and preserves budgets, usage, evidence and historical operation snapshots. It does not authorize inference.
5. Compare the cases below. Verify each suspended stack upgrades before dispatch. Review the effective settings and obtain fresh authorization before starting a previously approved campaign. For rollback, drain and restore the matching release and state together in isolation. Never replay uncertain work.

| Rehearsal | Expected outcome |
| --- | --- |
| Fresh, upgraded and imported campaigns with the same bindings | Same policy, approval digest, role permissions, concurrency and resource limits |
| Built-in file checks and reviewed project evaluator | Both support advisory checks. Only a registered workload accepts a size. |
| Changed checks image, missing evaluator, missing model or exhausted budget | Changed approval or blocked start with a remedy. No additional allowance. |
| Older active research operation | Upgrade fails transactionally. Drain or reconcile using the compatible release. |
| Two independent investigations with a grade in progress | Independent work can proceed. An older passing result cannot replace a newer research tip. |

Run the [controller release checks](controller-validation.md#concurrent-campaign-release-checks) on Linux. The database and mounted tests use synthetic repositories. They cannot certify Kubernetes admission or a project's actual workload.

## Retired and retained paths

The controller accepts director version 7 for new research work and version 3 for the separate promotion workflow. The former feature-dependent MCP profiles, overlap switch and lookup-specific controller checks are retired. Chat and draft access remain separately scoped. Resource ceilings and narrower publication rules are permissions.

The offline importer and historical receipt readers are needed for existing state. Local CLI experiments, project launchers and their [agent adapters](legacy-contracts.md) still have callers outside the subscription controller. Remove an adapter when its entry points have migrated and the replacement can verify the original receipts, reproduce the fixture and preserve accounting.

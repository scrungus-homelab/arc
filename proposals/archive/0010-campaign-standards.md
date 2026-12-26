# 0010 — One campaign standard

**Status** Done · **Proposed** 2026-12-24 · **Completed** 2026-12-26

Implemented in [ARC aede432](https://github.com/scrungus-homelab/arc/commit/aede432356bff2f3fd9cb9a9317710c83739608b). See the [upgrade and recovery matrix](https://github.com/scrungus-homelab/arc/blob/aede432356bff2f3fd9cb9a9317710c83739608b/docs/campaign-standard.md) and [measurement contract](https://github.com/scrungus-homelab/arc/blob/aede432356bff2f3fd9cb9a9317710c83739608b/docs/projects.md#advisory-measurements).

## Shipped decisions

Every subscription campaign uses effective policy v1. The controller derives it from the campaign, repository, reviewed grants and image pins. The dashboard shows the effective settings and remedies for missing prerequisites. A project owns its workloads, inputs and success criteria. ARC owns isolation, resource accounting, evidence and approval.

| Area and owner | Classification and resulting behaviour | Migration and verification |
| --- | --- | --- |
| Controller and agent tools | Standard. One tool set per research role. Chat and drafts retain separate read access. | Drain old work before director 7. Check role permissions and contract negotiation in `test_turn_mcp` and `test_knowledge`. |
| Evaluator review | Standard. Workers and the Analist can request advisory checks. Validation requires agreement from the Analist and Mastermind. Only the human-approved primary evaluator can qualify a change. | Remove the opt-in profiles. Keep reviewed workload bindings, ceilings and stricter nomination rules. Check `test_evolution` and `test_mounted`. |
| Scheduling | Standard. A confirmed evaluator Job frees the planning slot. Dependencies, budget, stale results, and capacity still constrain work. | Migration 7 discards the overlap switch and invalidates existing subscription approvals. Check `test_scheduling`, `test_exploration` and `test_live_controller`. |
| Campaign owner and project | Reviewed values. Model, reasoning, concurrency, editable paths, resource ceilings, workloads, seed batches, retention and review allowances reflect the approved work. Explicit zero allowances remain binding. | Compare effective settings and approvals in `test_controller`. Verify batches, evidence, reservations and resource limits before changing them. |
| Fleet operator | Required infrastructure. Mounted transport, verified images, repository access, credentials and available capacity. GPU jobs require an isolated GPU scheduler. | Verify the child charts and image pins for all workspaces. A suspended workspace upgrades before dispatch. Missing requirements block work. See `test_personal_stack` and `test_deploy_fleet`. |
| History and recovery | Historical readers. Import frozen bindings once. Preserve the original evidence, balances, holds and unresolved receipts. | Keep readers while archived records require them. Remove each after an independent reader can verify the original records. See `test_controller`, `test_allowance` and `test_mounted`. |
| Local execution | Separate local CLI, registered project and synthetic fixture entry points still have active callers. They cannot select a different subscription contract. | Retire each adapter when its callers have migrated and the replacement reproduces the fixture and accounting. See `test_cli` and the [adapter inventory](https://github.com/scrungus-homelab/arc/blob/aede432356bff2f3fd9cb9a9317710c83739608b/docs/legacy-contracts.md). |

The rehearsal used a disposable database created by the previous release. An interrupted migration rolled back and the previous reader verified the receipt and artifact. Two upgrade passes preserved the ledger and generated no work or votes. Fresh, imported and upgraded policies produced identical roles, approval digests, settings and passing and failing CPU outcomes. The integrated release passed 489 Linux tests, the mounted evaluator and bootstrap rehearsals, the dashboard suites and documentation checks.

## Original proposal

**Decision requested** Review every campaign opt-in and compatibility path. Define a single supported standard for new and migrated campaigns, with a documented reason for each remaining difference.

## Problem and goals

Two campaigns with the same inputs can get different tools, evidence or recovery behaviour because they enrolled at different times. Operators need to know what a campaign will actually do, what prevents it meeting the current standard and how to migrate it.

Keep project objectives, hardware requirements, evaluator implementations, resource ceilings and spending permissions explicit. Standardising a capability never grants permission to spend, publish or change the primary acceptance gate.

## Proposed review

1. Inventory flags, environment defaults, missing-field branches, database versions, deployment templates, project manifests, CLI and dashboard controls, and legacy readers. Trace each from onboarding through scheduling, agent tools, settlement and recovery. Record the current default, resulting behaviour, affected campaigns, test coverage, owner and removal criteria.
2. Classify each difference as a standard capability, a reviewed policy value, an infrastructure prerequisite, a historical reader or a migration to retire. Require a rationale and review date for temporary exceptions. Check inline and mounted execution, agent profiles, evaluator evolution and voting, batching, concurrency, observation retention and import adapters.
3. Define one versioned effective configuration shared by preflight, approval binding, dispatch, recovery and the Research panel. Report missing prerequisites and the migration needed. Avoid silent fallback to a weaker execution mode.
4. Publish a migration matrix and a removal sequence. Start with the lowest-risk differences. Review changes affecting authority, isolation or cost individually.

## Worked example and trust boundaries

A new campaign and a first-generation import both expose [campaign knowledge](0002-campaign-knowledge.md). The older campaign may have gaps in historical observations. A one-time evidence import can supply reviewable leads. Both campaigns use the same review rules from then on. A zero turn allowance prevents new paid reviews while leaving the graph readable.

The controller computes effective settings deterministically. Keep historical receipt readers isolated from new execution paths. An operator can preview a campaign's version, missing prerequisites and approval changes without exposing private data or invoking an agent.

## Failure modes, migration and rollback

Rehearse on disposable copies. Back up PostgreSQL, Git references, artifacts, approvals and the spending ledger together. Pause and drain work before changing execution contracts. Reconcile uncertain operations under their original contracts. Preserve immutable receipts, votes and usage. A changed approval binding requires fresh review. Never start work as a migration side effect.

Apply migrations transactionally where possible, record checkpoints and verify retries. On failure leave the campaign paused. Verify the earlier reader can interpret new records before rolling back binaries. Reconcile external writes before restoring state. Keep historical decoding until archived evidence remains independently readable.

## Alternatives and trade-offs

Permanent opt-ins simplify isolated trials but multiply test combinations. A forced simultaneous upgrade reduces version skew at the cost of a larger recovery risk. Prefer staged migration with the same end state and explicit retirement criteria.

## Milestones and acceptance tests

- Publish the inventory and classify every difference. Link each removal to its migration, tests and operating instructions.
- Compare a fresh campaign, a frozen first-generation import and a recently upgraded campaign on synthetic CPU work. Equivalent policy and resources must yield matching tools, review rules, approval checks and lifecycle behaviour.
- Exercise missing prerequisites, zero budget, stale approval, an interrupted upgrade, duplicate application and rollback. Verify no extra dispatch, charge, vote or Git write. Confirm old receipts remain readable.
- Remove superseded branches only after checking the migration matrix and rehearsing recovery.

## Original open decisions

Which capabilities require infrastructure changes before they can become standard? How long must historical readers be maintained? Which exceptions need operator review at each release?

This review grants no authority to migrate live campaigns, expand budgets or remove compatibility paths.

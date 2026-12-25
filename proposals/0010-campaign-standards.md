# 0010 — One campaign standard

**Status** Proposed · **Date** 2026-12-24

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

A new campaign and a first-generation import both expose [campaign knowledge](archive/0002-campaign-knowledge.md). The older campaign may have gaps in historical observations. A one-time evidence import can supply reviewable leads. Both campaigns use the same review rules from then on. A zero turn allowance prevents new paid reviews while leaving the graph readable.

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

## Open decisions

Which capabilities require infrastructure changes before they can become standard? How long must historical readers be maintained? Which exceptions need operator review at each release?

This review grants no authority to migrate live campaigns, expand budgets or remove compatibility paths.

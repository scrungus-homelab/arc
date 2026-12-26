# ARC proposals

Use this directory for design decisions that need review before implementation. A proposal records intent. The [production roadmap](../docs/production-roadmap.md) tracks approved work, and the [project API](../docs/projects.md) describes shipped contracts. A proposal grants no deployment, campaign, spending or publication authority.

## Active proposals

| ID | Proposal | Status | Decision requested |
| --- | --- | --- | --- |
| 0003 | [Concurrent autonomous research](0003-concurrent-research.md) | Accepted | Schedule independent investigations under one mastermind with configurable concurrency and a shared budget. |
| 0006 | [Multi-tenancy with independently editable ARC deployments](0006-multi-tenancy.md) | Proposed | Route arc.lab by login to the admin on main or a regular user on their own branch in the same cluster. |
| 0008 | [From campaign findings to ARC improvements](0008-framework-improvement.md) | Proposed | Trial private extraction and synthetic reproduction before considering a dedicated ARC research campaign. |
| 0011 | [Deterministic execution replay and counterfactual experiments](0011-deterministic-replay.md) | Proposed | Trial isolated replay and separately budgeted branches on a synthetic CPU workload. |

## Archive

| ID | Proposal | Status | Recorded | Implementation |
| --- | --- | --- | --- | --- |
| 0001 | [Adaptive evaluators with a protected research objective](archive/0001-adaptive-evaluators.md) | Done | 2026-12-24 | [ARC fc92b45](https://github.com/scrungus-homelab/arc/commit/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef) |
| 0002 | [Curated campaign knowledge](archive/0002-campaign-knowledge.md) | Done | 2026-12-25 | [ARC c88b015](https://github.com/scrungus-homelab/arc/commit/c88b015f6339a211def3f6cadc9bd7e8a44bb556) · [Onboarding 6eb7268](https://github.com/scrungus-homelab/arc/commit/6eb7268a0045f875c7cc564567aeecd16e330c52) |
| 0004 | [Agent-directed context and MCP coordination](archive/0004-agent-directed-context.md) | Done | 2026-12-24 | [ARC 2d18904](https://github.com/scrungus-homelab/arc/commit/2d1890462a5d127d9e0456f2a9818e5edc5d4a80) |
| 0005 | [UI overhaul](archive/0005-ui-overhaul.md) | Done | 2026-12-23 | [PR #40](https://github.com/scrungus/arc/pull/40) |
| 0010 | [One campaign standard](archive/0010-campaign-standards.md) | Done | 2026-12-26 | [ARC aede432](https://github.com/scrungus-homelab/arc/commit/aede432356bff2f3fd9cb9a9317710c83739608b) |

Mark a proposal **Done** when its agreed scope has shipped. Record the date and implementation link in the proposal, then move it to `archive/` with its original filename. Move its row from the active table to the archive and update relative links. Preserve the original design and decision history.

## Writing a proposal

1. Check both tables and directories on the target branch for the next free four-digit ID. Use `NNNN-short-title.md`. Keep the ID stable, resolve collisions before merging and add a row to the active table.
2. Begin with a short executive summary that stands alone. Explain the problem, the proposed change, the main risk and the decision needed. Put the implementation detail below it.
3. Distinguish the current behaviour at a named revision from the design. Link to the source and existing contracts. Label example values and unimplemented interfaces explicitly.
4. Keep product-specific logic and private evidence in the owning project. Use synthetic examples here. State which changes belong to ARC, products or infrastructure.
5. End with a first independently testable slice. A new contributor should know where to start, what must remain unchanged and how to demonstrate success.

Use the headings below as a starting point. Omit irrelevant sections and add diagrams or examples when they clarify a decision.

```markdown
# NNNN — Title

**Status** Proposed · **Date** YYYY-MM-DD · **Baseline** Git revision
**Decision requested** One sentence specifying the scope.

## Executive summary
## Current behaviour and problem
## Goals and non-goals
## Proposed design and worked example
## Interfaces, data ownership and trust boundaries
## Failure modes, migration and rollback
## Alternatives and trade-offs
## Delivery milestones and acceptance tests
## Open questions and decision record
```

Use **Draft** for incomplete designs, **Proposed** for review, **Accepted** for an agreed design, **Deferred** or **Rejected** for a recorded decision, and **Superseded** when a newer proposal replaces it. Record the date, scope, rationale and decision link when the status changes. An accepted design can still be unimplemented. Link the delivery issues, PRs and revised operating docs as they become available. Preserve previous decisions and cross-link replacements.

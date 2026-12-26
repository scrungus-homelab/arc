# ARC documentation

Use the [production roadmap](production-roadmap.md) for remaining implementation work, acceptance tests and campaign approval gates.

For Kubernetes research campaigns, follow the [campaign onboarding runbook](campaign-onboarding.md). Verify the GitHub App installation and repository scope before enrollment and obtain separate first-run approval.

## Current release

- [Public documentation guide](public-documentation.md) covers writing, coverage checks and the editorial backlog.

- [Quick start](../README.md) runs a local synthetic experiment.
- [Operator guide](operator-guide.md) covers execution, approvals and evidence.
- [Project API](projects.md) explains how to register a reviewed evaluator.
- [Research integration](research-integration.md) describes upstream polling and draft production proposals.
- [Inference backends](inference-backends.md) and [worker executors](worker-executors.md) describe the execution boundaries.
- [Development notes](../DEVELOPMENT.md) record implementation decisions and limitations.

## Kubernetes controller

- [Instrument Split](instrument/README.md) covers the operator dashboard, visual evidence and browser tests.

- [Research director](research-director.md) describes the feature branch, evidence model, staging rehearsal and rollout gates.

- [Production operations](controller-production.md) covers release promotion, execution, verification and outstanding gates.

- [Controller delivery plan](controller-plan.md) describes the target architecture, rollout sequence and campaign cutover.
- [Validation plan](controller-validation.md) defines the release gates, evidence and rollback tests.

- [Controller staging guide](controller-staging.md) covers the operator interface, import, native sandbox and remaining release gates.

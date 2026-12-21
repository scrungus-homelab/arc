# ARC documentation

## Current release

- [Quick start](../README.md) runs a local synthetic experiment.
- [Operator guide](operator-guide.md) covers execution, approvals and evidence.
- [Project API](projects.md) explains how to register a reviewed evaluator.
- [Research integration](research-integration.md) describes upstream polling and draft production proposals.
- [Inference backends](inference-backends.md) and [worker executors](worker-executors.md) describe the execution boundaries.
- [Development notes](../DEVELOPMENT.md) record implementation decisions and limitations.

## Proposed Kubernetes migration

- [Controller delivery plan](controller-plan.md) describes the target architecture, rollout sequence and campaign cutover.
- [Validation plan](controller-validation.md) defines the release gates, evidence and rollback tests.

These plans describe future work. The current CLI and operator guide remain authoritative until each feature ships.

- [Controller staging guide](controller-staging.md) covers the offline importer and synthetic controller tests.

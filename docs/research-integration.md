# Research branches and production changes

Each registered campaign has one persistent accepted tip and one GitHub branch named `arc/research`. Give a repository a single writing campaign. Workers receive a snapshot without Git history, credentials or push access. The controller owns Git operations and PR creation.

Bind a Research instance to a campaign with a trusted grade callback, repository and remote.

The first publication expects a missing research branch or the exact local tip. A conflicting remote, rewritten upstream history or missing registration on a bound campaign stops execution. Preserve the accepted directory with the campaign database. It contains the object store, accepted jobs, receipts, upstream decisions and publication state. Restore them together after a failure.

## Planner behavior

ARC polls upstream on resume and before planning. There are no webhooks. It includes the main and research commit IDs, separate reviewed and integrated positions, recent decisions, a bounded diff and conflict information. The `project_changed` flag reports changes to the reviewed package separately from the product diff. An upstream merge preserves package files without activating them. Treat repository text as untrusted. If the packet says it was truncated, defer work that depends on missing evidence.

| Choice | Effect |
| --- | --- |
| `upstream:merge` | Test a clean Git merge against the current accepted tip. |
| `upstream:adapt` | Supply an exact replacement for a changed file, or select whole-file versions for conflicts. |
| `upstream:delegate` | In serial mode, ask the metered snapshot worker to resolve a single conflict in a project-approved path. |
| `upstream:defer` | Explain why work can proceed. Keep the upstream delta visible until integrated. |
| `research:propose` | Recheck both revisions and create a draft PR from a fixed snapshot branch for human review. |

For adaptation, use the prediction field for a JSON object such as `{"src/lib.rs":{"old":"unique old text","new":"adapted text"}}`. Include every conflicting path. A value of `"main"` or `"research"` replaces the entire file with that side. Unsupported deletions and structural conflicts need manual review. Async planners can decide integrations while workers are idle. Use a serial tranche for delegation.

An accepted worker result advances the journaled tip through the existing evaluator. No extra approval step is added. ARC publishes the accepted commit and the next worker starts there. A pending publication is retried on resume. Main is never a push target. Explicit deferral permits independent work and blocks production proposals until integration.

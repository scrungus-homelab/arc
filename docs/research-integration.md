# Research branches and production changes

Each registered campaign has one persistent accepted tip and one GitHub branch named `arc/research`. Give a repository a single writing campaign. Workers receive a snapshot without Git history, credentials or push access. The controller owns Git operations and PR creation.

## Kubernetes coordinator candidate

The mounted controller polls at the first planning reservation after approval
or resume and before each subsequent planning turn. A paused or blocked
campaign does no remote work. The controller checks the research tip, compares
the last observed and reviewed main tips with current history and records the
merge base separately. It stops if ancestry cannot be established within
512 commits or if multiple merge bases make integration ambiguous. The
dashboard shows the latest observation time. The diff covers only approved
paths and excludes changes already integrated on the research branch.

The mastermind can submit one object in `.arc-actions.json` with a `kind`
from the table below, the observed `main` SHA and a rationale in `body`.
A defer decision leaves main pending. The other three choices consume the
normal worker reservation. ARC requires every differing target path and
rejects unrelated edits. Merge requires exact upstream bytes. Adapt permits
replacement content on the target paths. Delegate is restricted to one
conflicting target. A path modified on both sides is conservatively considered
a conflict even when individual hunks might merge cleanly.

Truncated changes, unsupported file types, edits outside the reviewed scope
and package changes cannot be auto-integrated. Review them independently.
Only a passing fresh evaluation can lead to a two-parent commit. The controller
checks main again before pushing to the leased research ref. A remote change
after the last check is still possible. Recheck both refs during promotion.
A lost response is reconciled by comparing the expected remote SHA without
repeating the push. For paused campaigns run `python -m arc_lab.controller promotion-check NAME`
in the scheduler. This read-only command checks the dedicated repository
binding, unresolved work, most recent accepted tip, evaluator and package
agreement, integration of the current main tip and the full changed file set.
It rechecks both refs and rejects an existing snapshot that points elsewhere.
The comparison fingerprint binds the entire baseline, delta and reviewed policy.
It never returns the source files. The strongest successful result is
`benchmark_required`. It grants no publication authority.

A production draft still requires a fresh isolated benchmark on those refs
and separate, repository-scoped PR authorization. Never use the product SSH
deploy key as a PR credential. Neither an accepted change nor a smoke test
is sufficient for promotion.

## Local Research interface

The local proposal workflow creates a fixed snapshot with a create-only
lease after fresh grading. It records the intent before requesting a draft.
If delivery is interrupted, retrying the same proposal only searches for the
original repository, branch, head and body. A missing or mismatched result
requires manual reconciliation. A custom proposal callback must implement
the keyword-only `lookup_only=True` mode without creating a PR.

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

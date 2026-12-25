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

The mastermind can call `upstream.recommend` once with a `choice` of `merge`,
`adapt`, `delegate` or `defer`, the observed `main` SHA, a unique `request_id`
and a rationale in `body`. The controller rechecks the snapshot at settlement.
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
It never returns the source files. A fresh candidate returns
`benchmark_required`. The command always reports `publishable=false`.

### Promotion of a paused campaign

Keep campaign execution paused. Run these commands inside the scheduler with
operator access. Each step has a separate purpose and authorization.

1. Run `python -m arc_lab.controller promotion-check NAME`. Record the revision,
   comparison digest, main and research tips, package and acceptance receipt.
2. Review a nonempty `promotion_criteria` object in the registered policy with
   the product owner. The mounted evaluator must support the
   [promotion contract](projects.md#promotion-benchmarks). Recheck after a
   policy change. With explicit compute approval run
   `python -m arc_lab.controller promotion-benchmark NAME --revision REV --comparison SHA256`.
   Repeating the same request returns the existing operation. It consumes
   evaluator resources only. A campaign cannot resume while the Job is active.
3. Inspect Git review and Research in the dashboard. Repeat the read-only
   check. A `review_required` result binds the benchmark receipt to the same
   policy and branch tips. Inspect the checks and both sets of measurements.
   A stale result, smoke test or `not_qualified` cannot open a PR.
4. For a routed owner campaign, verify the repository's draft permission
   on the GitHub App bridge. The controller uses the bridge for this operation.
   Personal campaigns require management publication. Research branch access
   alone never grants draft access.

   For a separately authorized direct proposal client, use a private GitHub App installed on
   selected product repositories with pull requests read/write permission.
   For private refs, review Contents read-only access with the owner.
   When the installation grants this permission, ARC requests it for the
   selected repository. Keep Contents write disabled. Verify the installation
   permissions after saving the App settings. A successful PR list request
   alone cannot verify draft creation.
   Mount its numeric ID and private key under `/proposal-keys/NAME/` as
   `app-id` and `app.pem`. ARC obtains a short-lived token scoped to the
   single repository and rejects additional permissions. For an existing
   static setup mount a dedicated repository-scoped GitHub token with pull request read/write access read-only at
   `/proposal-keys/NAME/token` on the controller. Keep proposal access separate from
   the GitHub App used for research and out of evaluator and agent workspaces. Without this mount the command
   stops before snapshot publication. Confirm that disclosing the internal
   receipt link and commit IDs to the repository audience is appropriate.
5. Run `python -m arc_lab.controller promotion-draft NAME --revision REV --receipt SHA256`
   with the reviewed benchmark receipt digest. ARC journals intent, creates
   the fixed snapshot if needed and requests a draft against main. Reviewers
   must recheck the refs and evidence before merging. ARC never merges it.

After any uncertain response, repeat the same draft command for lookup only.
ARC requires one open draft on the same repository, matching head and base,
exact evidence body and unchanged snapshot. If GitHub has no matching PR,
inspect the remote and audit record manually. Never delete an intent to retry.
The dashboard displays the last verified event and links to GitHub for live status.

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

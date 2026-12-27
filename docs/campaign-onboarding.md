# Onboard a Kubernetes research campaign

Start here when adding a product to the shared controller. The controller owns scheduling, accounting and Git publication. Each product owns its research policy and evaluator. Keep the campaign paused until its owner approves the exact first live trial.

## Rehearse without a product or a subscription

From the root of a clean ARC Git checkout with Git and Python 3.11 or newer, run
`python3 examples/onboard.py`. This [local exercise](../examples/onboard.py)
creates a disposable product, pins its evaluator, grades two commits, reads
both receipts back and removes the temporary state. Expect one `passed` and
one `failed` receipt and an overall exit code of zero.

For a [controller rehearsal](../runner/exploration/README.md), use a Linux
controller environment with `requirements-controller.txt` installed and libpq
pointing to disposable PostgreSQL with permission to create schemas. Confirm
the database is disposable before setting the test flag. From the ARC root run

```sh
ARC_TEST_POSTGRES=1 python3 -m unittest discover -s tests -p test_exploration.py -v
```

Expect all five tests to pass with zero skips. This exercises planning,
rejection, recovery and accepted Git publication against an isolated fixture.
No production credentials, external repositories or real inference are used.

## 1. Identify ownership and freeze existing work

Record the campaign slug, product owner/repository, objective, model and effort, approved editable files, benchmark, acceptance thresholds, safety checks, resource needs, token allowance, outstanding work and rollout owner. Use one writer per repository. Find the actual running launcher and database before migrating. Freeze the old writer, preserve Git objects, LFS payloads, raw measurements, SQLite journals and receipts, and take a consistent backup. Compare local, remote and ledger tips. Record unknown usage and missing Jobs without retrying them.

Use an existing accepted research tip. Create a missing branch only after approval of the transition. This example fails if the remote branch already exists.

```sh
git ls-remote origin refs/heads/main refs/heads/arc/research
git push --force-with-lease=refs/heads/arc/research: origin "$VERIFIED_TIP:refs/heads/arc/research"
```

Preserve the old branch during cutover. Review the exact commit containing the product's [project package](projects.md). Run local registration and evaluation against both a positive control and a bad candidate. Project registration in a local ARC home is independent of the cluster.

## 2. Verify GitHub App access

For a personal workspace, use [New campaign](#repository-selection-in-new-campaign). For an operator-managed product, match the repository name and numeric ID in the controller and management configuration. Verify the App installation belongs to the expected owner and includes that repository. Keep the signing key in management. The controller uses the internal Git service over TLS. Each Git operation uses a short-lived installation token scoped to the repository.

For a reviewed product, check the expected branch tips from the running controller before enabling work.

```bash
arc_controller() {
  kubectl -n "$NS" exec deploy/arc-controller -- python3 -B -m arc_lab.controller "$@"
}
arc_controller preflight "$NAME"
```

Before creation, expect `registered=false` and both remote commits. Check the values against the operator's independent branch inventory.

## 3. Build a protected evaluator

For production, follow the [mounted workspace contract](projects.md#mounted-workspace-v1).
Pin the launcher, transfer and evaluator images together. Select `transport: mounted-v1`
and review [evaluator limits](controller-production.md#candidate-evaluator-resource-controls).
Run preflight on the paused campaign. It builds a planning packet in memory,
checks the current research and main refs, measures the encoded request and
checks the mounted path and byte limits. Results describe the current planning
input only. The controller validates the actual handoff again at dispatch.
Exercise a multi-megabyte handoff, tamper rejection and restoration
of sealed evidence. The subscription probe must pass both exact file checks.

Install the [evaluator network filter](projects.md#mounted-evaluator-isolation)
before reading input. For mounted grading, write the bound record with
`mounted.write` and return only its header to the termination log. Preserve the
output volume through verified collection. Check that a child process cannot
open TCP or UDP sockets. Require denied access to other campaigns' claims.
Record GPU admission, queue and completion evidence separately when applicable.

#### Legacy recovery


Write a JSON object under 3,800 bytes to /dev/termination-log containing operation, role, binding (SHA-256 of uncompressed canonical JSON), verdict and nonempty evidence. Only passed allows publication. Use measured for smoke comparisons. Keep evidence self-contained or persist referenced artifacts independently. The current evaluator has no network or credentials, four CPU cores, 8 GiB RAM and a two-hour deadline. A GPU-dependent project needs a separately reviewed executor before enrollment.

#### Image acceptance

See [the example evaluator](../runner/native/grade-example.py) and [Job renderer](../arc_lab/controller/live_jobs.py). Run the actual image in the isolated evaluation namespace with positive, negative and measurement controls. Save image, baseline, package, Job UID, input digest and results. Do not substitute a synthetic evaluator for a product.

## 4. Bind policy and create paused

Use **New campaign** to select the repository, objective, model and budget. Add file checks or verify the reviewed evaluator grant. Save the campaign paused. Use **Research settings** to compare the effective values with the approved scope. Keep evaluator bindings and images under operator control.

For migrations, use the [offline grant import](campaign-recovery.md#rehearse-the-offline-grant-import) with the reviewed snapshot and matching repository inventory. Follow the [upgrade checklist](campaign-standard.md) before releasing the stack. A registered project can supply a [measurement workload](projects.md#advisory-measurements) in addition to the standard file diagnostics.

Budget is a cumulative ceiling, including imported spend. Reserve is a per-turn admission allowance. The CLI reports usage after each call, so a single call can overrun a reservation. ARC records the actual charge once and processes the verified result. Exhaustion stops new paid turns. A completed worker patch can still be graded. Once running, the campaign reserves turns separately. A final review can use a single remaining turn. See [concurrent investigations](research-director.md#concurrent-investigations). Do not reuse a repair grant as a general allowance.

Review the model and reasoning level for the Mastermind, Worker and Analist in **Configure**. The campaign can share one selection or set each role separately. Changes affect the approval binding. Pause and drain work before changing the approved settings. Verify preflight and obtain authorization before restarting.

See [Model analytics](model-analytics.md) for comparisons across settings.

For a migration, use the [frozen history import procedure](controller-staging.md#rehearse-an-import) on a disposable copy first. Import once into the stopped destination. Verify the report and all evidence hashes before starting the controller. Keep original pins until reviewed. To replace a token limit, pause the campaign, let active work finish and edit **Token budget** in **Configure**. Enter the new total including tokens already used. Saving leaves the campaign paused. Review any changed approval before resuming. The total must cover spent and reserved tokens. Missing receipts still require reconciliation.

Every campaign includes PostgreSQL knowledge. Before the first run or after a frozen history migration, [preview historical leads](projects.md#importing-historical-knowledge-once) while paused. This step is only for pre-existing evidence.

If an imported campaign uses an earlier package, review the new package and evaluator controls, record the evidence digest and bind the approved package while paused. Binding invalidates prior start approval and preserves the import report.

```bash
arc_controller bind-package "$NAME" --revision "$REVISION" --package "$PACKAGE_SHA" \
  --evidence "$EVIDENCE_SHA256"
```

Run preflight again. Each historical finding requires independent evidence. An operator may record one resolved import finding with the exact current revision, original source digest, finding text, and evidence digest. Save the evidence outside the pod.

```bash
arc_controller review-import "$NAME" --revision "$REVISION" --source "$SOURCE" \
  --finding "$FINDING" --evidence "$EVIDENCE_SHA256"
arc_controller preflight "$NAME"
```

This does not amend budgets, waive unknowns, or authorize inference. Stop on any mismatch, outstanding submission, ambiguous usage, exhausted ceiling or missing login. Keep a record of the review. Never clear blockers using raw SQL.

## 5. First live run and rollback

1. Verify one active writer, matching controller release, healthy database and off-node backup, subscription login, enforced admission, isolated network, image pins, Git refs, policy digest and effective allowance. Confirm no old scheduler is running. Run the [release checklist](controller-validation.md).
2. Obtain explicit first-run approval per campaign with the exact import report, objective, model, evaluator, branch and allowance. Select **Start** only after approval. Creating, configuring or deploying a campaign never authorizes a run.
3. Watch the mastermind, worker and evaluation Jobs. Verify that the operation received one charge per provider turn. Compare evidence against the expected candidate. Confirm main stayed unchanged and the research branch advanced only on a passing verdict. Each new planning cycle fetches main and the research tip. The current controller supplies a scoped diff to the planner for adaptation or deferral.
4. Verify no new inference starts after budget exhaustion. Review actual spend and Git state before authorizing more trials. Product promotion is a separate [human-reviewed workflow](research-integration.md).
5. On ambiguity, pause and drain. Preserve the namespace, original Job and pod IDs, turn journal, database, source and Git refs. Do not replay a turn, infer a missing receipt, resubmit missing work, or reset a ref. Reconcile evidence before resuming. Roll back the image digest only with a compatible database and one active writer. Restore a backup in isolation first.

Hand off the product and framework pins, repository ID, policy digest, branch tips, preflight result, test receipts, approvals, unresolved items, backup location and rollback owner. Report what ran and what remains paused.

## Repository selection in New campaign

From New campaign, open Choose repositories on GitHub. Install the App on the personal account recorded in Accounts. Select all repositories or a subset. To start a new project, use Create on GitHub and include it in the installation.

Leave the wizard open. It checks every four seconds while waiting for repositories and checks on return from GitHub. The picker includes available personal repositories and configured products. Archived and disabled repositories are excluded. Personal repositories may have multiple campaigns. Only one writer can run at a time. The wizard preserves unsaved edits.

ARC verifies the repository identity and default branch on submission. An empty repository can be attached. Campaigns start paused. For file checks, select Configure and supply your grading rules. Start authorizes the campaign within its saved budget and publishes passing candidates through the management publisher. Research opens the graph. Pause stops new work and drains the current operation.

### Starting with an empty repository

For a campaign attached before the first commit, ARC uses a deterministic empty Git revision as both package and base. ARC reconstructs this empty commit locally. The evaluator must accept an empty input tree and allow new files in the approved paths. The first accepted change creates `arc/research` with a lease that requires the branch to be absent. No placeholder is pushed to main. If someone initializes the repository first, review the new branch and update the binding before continuing.

### Campaign settings and execution

The controller derives the policy from the verified GitHub selection and saved campaign fields. Creation and edits record the policy digest. Start binds the effective policy. Resume checks the existing approval before scheduling. Saving changes leaves the campaign paused. A queued start becomes invalid if its binding changes.

The default branch provides the starting revision. Accepted work goes to `arc/research`. The default scope `["**"]` includes editable text files and new files within ARC's existing path and size limits. Hidden paths, symlinks and executables are excluded. An evaluator binding may narrow that scope. Defaults are medium director effort, low worker effort, 300 seconds per turn and an 80,000 token reservation per role. A turn can start with a positive unreserved balance. Estimates use recent receipts and shrink to fit. Settle actual usage once, release verified holds and pause when the balance is exhausted. CPU evaluator limits default to four cores, 8 GiB each of memory and scratch, one concurrent evaluation and a two-hour deadline.

File checks use a digest-pinned offline evaluator. Configure accepts a checks array of 1–32 objects within 8 KiB. Each has a relative path, test and nonempty string value. Supported tests are contains, excludes, equals and json-equals. All specified files must exist in the candidate and every check must pass. A null checks value clears the evaluator. The checks describe observable file contents. Use a separately reviewed evaluator for code execution or benchmarking. Keep protected inputs out of these visible rules.

A budgeted run retries at most two consecutively failed turns with verified charges. Unknown charges hold the subscription slot. Terminal infrastructure failures during grading have two retries in fresh isolated workspaces. Failed grades remain research evidence. ARC retires disposable scratch volumes after verifying archived receipts and checking no live pods use them. An uncertain publication is reconciled against the exact commit and original repository lease. Unexpected changes to arc/research stop the operation. Production promotion remains a separate decision.

The campaign API cannot override a trusted evaluator image, branch or granted paths. Keep grants in the campaign database. See [offline grant import](campaign-recovery.md#rehearse-the-offline-grant-import) before migrating an existing deployment.

## Agent environment

Use **Secrets** to save a workspace variable. The dashboard never displays a
saved value again. In **New campaign** or **Configure**, open **Agent environment**
to select keys and optionally limit research HTTPS to eight public hosts. Enter exact
DNS names without paths or ports. Without keys or restrictions, public HTTPS and web search are available.
Selecting keys limits research HTTPS to listed hosts, including none. Either
restriction disables research web search. Package builds use separate registry access. Existing campaigns keep their grants when paused.

Both research roles and programs they launch can read every selected value.
Treat granting a key as sharing it with the repository, its dependencies and the
model. An agent can send it to any allowed service or encode it in output.
Literal disclosure checks are best effort. Use narrowly scoped, expendable keys.
Keep values out of prompts, chat, Git and evaluator configuration. Chat has web search and can use keys in the private peer shell.
Evaluators and login jobs receive no grants.

Use a proxy-aware HTTPS client. Only CONNECT to port 443 is supported.
The managed proxy checks the host and the workspace proxy verifies a short-lived
signed public or host-specific grant and rejects private addresses. Clients that ignore the proxy
cannot connect directly. No headers are added by ARC.

Pause and drain work before changing grants. Clearing both lists restores public HTTPS. Remove a key from all campaigns before replacing
or deleting it. Select it again after replacement. For immediate containment
revoke the credential at its provider. ARC cannot retrieve copies already read.

### Operator rollout

Deploy the bootstrap role and admission policy before the provisioner. Wait
for each active controller namespace to receive the immutable arc-env-v1 Secret.
It contains independent random 32-byte hex strings in secret and egress.
Provision the same shape separately for the owner. The provider receives only
egress. Keep this Secret with the workspace for the life of its encrypted data.
Enable agentSecrets only with matching controller and subscription images and
the mounted turn API. Run schema migration before use. To roll back, pause and
drain affected campaigns and remove grants before reverting the runtime.
Preserve the keys and database together.

## Missions and goal recovery

The managed campaign stores its mission in the existing objective field. The mission stays in the approval digest. A goal change uses the campaign lock, agenda revision and goal event ledger. Check both the work snapshot and the current goal version before interpreting an older measurement.

On upgrade, run the normal migration twice against a disposable restored database. Verify the ledger is contiguous, every configured subscription has an agenda and each imported investigation retains its ID. Compare approval bindings, queue IDs, intent, balances, work counts and receipt counts with the original. Drafts without a mission have no agenda. Review legacy conclusions and ambiguous completion separately from budget exhaustion. Keep paused and suspended workspaces idle until the owner explicitly starts them.

If work appears idle, inspect the current goal, outstanding work, dependencies, coverage and incident cause. A direction wait requires an answer from the owner. A review failure needs a look at the last director receipt and any rejected proposal. Preserve the original charge. New guidance can wake an eligible campaign. Avoid deleting cursor or agenda records to force a retry.

If migration or dispatch verification fails, stop dispatch, retain the database and jobs, reconcile outstanding receipts once and fix forward. Never run a previous scheduler against the newer agenda or restore a database over later charges.
